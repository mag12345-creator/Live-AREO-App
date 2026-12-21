import streamlit as st
import requests
import math

def haversine(lat1, lon1, lat2, lon2):
    R = 3440.065
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

GRIFY_LAT = 47.769
GRIFY_LON = -122.402
GRIFY_ALT = 6000
GRIFY_SPEED = 210
VASHN_LAT = 47.841
VASHN_LON = -122.433
VASHN_ALT = 6000
VASHN_SPEED = 210

callsign_a = st.text_input("First Aircraft Callsign")
callsign_b = st.text_input("Second Aircraft Callsign")
spacing = st.number_input("Spacing Needed (NM)", value=5.0)
total_trip_length = st.number_input("Total Trip Length (NM)", value=400.0)

if st.button("Calculate"):
        data = None
    for attempt in range(3):
        try:
            response = requests.get("https://opensky-network.org/api/states/all?lamin=45&lamax=49&lomin=-124&lomax=-117", timeout=30)
            data = response.json()
            break
        except Exception:
            continue
    if data is None or data.get("states") is None:
        st.error("OpenSky did not answer, try pressing Calculate again in a few seconds")
        st.stop()
    plane_a = None
    plane_b = None
    for state in data["states"]:
        if state[1] is None:
            continue
        if state[1].strip().upper() == callsign_a.strip().upper():
            plane_a = state
        if state[1].strip().upper() == callsign_b.strip().upper():
            plane_b = state
    if plane_a is None:
        st.error("Could not find first aircraft")
    elif plane_b is None:
        st.error("Could not find second aircraft")
    else:
        lat_a = plane_a[6]
        lon_a = plane_a[5]
        alt_a = plane_a[7] * 3.28084 if plane_a[7] is not None else 0
        speed_a = plane_a[9] * 1.94384 if plane_a[9] is not None else 0
        heading_a = plane_a[10]
        lat_b = plane_b[6]
        lon_b = plane_b[5]
        alt_b = plane_b[7] * 3.28084 if plane_b[7] is not None else 0
        speed_b = plane_b[9] * 1.94384 if plane_b[9] is not None else 0
        heading_b = plane_b[10]
        if speed_a == 0 or speed_b == 0:
            st.error("One plane has no speed from OpenSky, try 2 planes that are in the air and moving")
        else:
            if heading_a is not None and 135 <= heading_a <= 225:
                dist_a = haversine(lat_a, lon_a, GRIFY_LAT, GRIFY_LON)
                target_alt_a = GRIFY_ALT
                target_speed_a = GRIFY_SPEED
                waypoint_a = "GRIFY"
            else:
                dist_a = haversine(lat_a, lon_a, VASHN_LAT, VASHN_LON)
                target_alt_a = VASHN_ALT
                target_speed_a = VASHN_SPEED
                waypoint_a = "VASHN"
            if heading_b is not None and 135 <= heading_b <= 225:
                dist_b = haversine(lat_b, lon_b, GRIFY_LAT, GRIFY_LON)
                target_alt_b = GRIFY_ALT
                target_speed_b = GRIFY_SPEED
                waypoint_b = "GRIFY"
            else:
                dist_b = haversine(lat_b, lon_b, VASHN_LAT, VASHN_LON)
                target_alt_b = VASHN_ALT
                target_speed_b = VASHN_SPEED
                waypoint_b = "VASHN"
            st.info(f"{callsign_a}: {dist_a:.1f} NM to {waypoint_a}, {alt_a:.0f} ft, {speed_a:.0f} kts, target {target_alt_a} ft at {target_speed_a} kts")
            st.info(f"{callsign_b}: {dist_b:.1f} NM to {waypoint_b}, {alt_b:.0f} ft, {speed_b:.0f} kts, target {target_alt_b} ft at {target_speed_b} kts")
            dist_a_hyp = (dist_a ** 2) + ((alt_a / 6076 - target_alt_a / 6076) ** 2)
            dist_a_act = math.sqrt(dist_a_hyp)
            dist_b_hyp = (dist_b ** 2) + ((alt_b / 6076 - target_alt_b / 6076) ** 2)
            dist_b_act = math.sqrt(dist_b_hyp)
            time_a = (dist_a_act / speed_a) * 60
            vector_slot = (dist_b - dist_a) / spacing
            vector_slot_actual = round(vector_slot)
            if vector_slot_actual == 0:
                vector_slot_actual = 1
            ideal_dist_b = dist_a + vector_slot_actual * spacing
            slot_accuracy = abs(dist_b - ideal_dist_b)
            vectoring_needed = slot_accuracy * 5
            gap = 0
            target = 0
            for _ in range(20):
                gap = (vector_slot_actual * spacing / speed_a) * 60
                target = dist_b_act / ((time_a + gap) / 60)
                if target > 453:
                    vector_slot_actual = vector_slot_actual + 1
                else:
                    break
            fuel_burned_vector = vectoring_needed * 13.1667
            estimated_trip_burn = total_trip_length / 395 * 13.1667 * 60
            required_fpm_b = (alt_b - target_alt_b) / (time_a + gap)
            st.success(f"{callsign_b} fly at {target:.0f} knots to maintain {spacing} NM for sequencing; {vector_slot_actual} slots behind {callsign_a}")
            st.success(f"{callsign_a} arrive to waypoint in {time_a:.1f} minutes, {callsign_b} arrive to waypoint in {time_a + gap:.1f} minutes")
            st.success(f"{callsign_b} saved {fuel_burned_vector:.1f} gallons (Estimated based on B737 performance)")
            st.success(f"{((fuel_burned_vector) / (estimated_trip_burn + (gap * 13.1667))) * 100:.1f}% Saved")
            st.success(f"Required FPM: {required_fpm_b:,.0f}FPM")
