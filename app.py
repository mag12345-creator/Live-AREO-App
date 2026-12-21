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

def safe_num(value):
    try:
        return float(value)
    except Exception:
        return 0

def normalize_callsign(raw):
    s = raw.strip().upper()
    mapping = {
        "AS": "ASA",
        "AA": "AAL",
        "DL": "DAL",
        "UA": "UAL",
        "WN": "SWA",
        "B6": "JBU",
        "NK": "NKS",
        "F9": "FFT",
        "HA": "HAL",
    }
    for two, three in mapping.items():
        if s.startswith(two) and not s.startswith(three):
            rest = s[len(two):]
            if rest.isdigit():
                return three + rest
    return s

def get_plane(callsign):
    url = f"https://api.adsb.lol/v2/callsign/{normalize_callsign(callsign)}"
    response = requests.get(url, timeout=15)
    data = response.json()
    planes = data.get("ac", [])
    if not planes:
        return None
    return planes[0]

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
    try:
        plane_a = get_plane(callsign_a)
        plane_b = get_plane(callsign_b)
    except Exception:
        st.error("Could not reach adsb.lol, press Calculate again")
        st.stop()
    if plane_a is None:
        st.error(f"Could not find {callsign_a} - check it is in the air right now")
        st.stop()
    if plane_b is None:
        st.error(f"Could not find {callsign_b} - check it is in the air right now")
        st.stop()
    lat_a = plane_a.get("lat")
    lon_a = plane_a.get("lon")
    alt_a = safe_num(plane_a.get("alt_baro"))
    speed_a = safe_num(plane_a.get("gs"))
    heading_a = plane_a.get("track")
    lat_b = plane_b.get("lat")
    lon_b = plane_b.get("lon")
    alt_b = safe_num(plane_b.get("alt_baro"))
    speed_b = safe_num(plane_b.get("gs"))
    heading_b = plane_b.get("track")
    if lat_a is None or lat_b is None:
        st.error("One plane has no position right now, try 2 planes in the air")
        st.stop()
    if speed_a == 0 or speed_b == 0:
        st.error("One plane has no speed right now, try 2 planes in the air and moving")
        st.stop()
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
    if dist_b < dist_a:
        callsign_a, callsign_b = callsign_b, callsign_a
        lat_a, lat_b = lat_b, lat_a
        lon_a, lon_b = lon_b, lon_a
        alt_a, alt_b = alt_b, alt_a
        speed_a, speed_b = speed_b, speed_a
        heading_a, heading_b = heading_b, heading_a
        dist_a, dist_b = dist_b, dist_a
        target_alt_a, target_alt_b = target_alt_b, target_alt_a
        target_speed_a, target_speed_b = target_speed_b, target_speed_a
        waypoint_a, waypoint_b = waypoint_b, waypoint_a
        st.warning(f"Swapped order - {callsign_a} is actually ahead, so it is now the leader")
    st.info(f"{callsign_a}: {dist_a:.1f} NM to {waypoint_a}, {alt_a:.0f} ft, {speed_a:.0f} kts, target {target_alt_a} ft at {target_speed_a} kts")
    st.info(f"{callsign_b}: {dist_b:.1f} NM to {waypoint_b}, {alt_b:.0f} ft, {speed_b:.0f} kts, target {target_alt_b} ft at {target_speed_b} kts")
    dist_a_hyp = (dist_a ** 2) + ((alt_a / 6076 - target_alt_a / 6076) ** 2)
    dist_a_act = math.sqrt(dist_a_hyp)
    dist_b_hyp = (dist_b ** 2) + ((alt_b / 6076 - target_alt_b / 6076) ** 2)
    dist_b_act = math.sqrt(dist_b_hyp)
    time_a = (dist_a_act / speed_a) * 60
    vector_slot = (dist_b - dist_a) / spacing
    vector_slot_actual = round(vector_slot)
    if vector_slot_actual <= 0:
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
