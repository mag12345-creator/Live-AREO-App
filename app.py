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

def bearing_to(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlon = lon2 - lon1
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    brg = math.degrees(math.atan2(x, y))
    return (brg + 360) % 360

def heading_error(track, brg):
    diff = abs(track - brg)
    if diff > 180:
        diff = 360 - diff
    return diff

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

def get_all_planes():
    url = "https://api.adsb.lol/v2/lat/47.6/lon/-122.3/dist/250"
    response = requests.get(url, timeout=20)
    data = response.json()
    return data.get("ac", [])

GRIFY_LAT = 47.769
GRIFY_LON = -122.402
GRIFY_ALT = 6000
VASHN_LAT = 47.841
VASHN_LON = -122.433
VASHN_ALT = 6000

callsign = st.text_input("Your Aircraft Callsign")
spacing = st.number_input("Spacing Needed (NM)", value=5.0)
total_trip_length = st.number_input("Total Trip Length (NM)", value=400.0)

if st.button("Calculate"):
    try:
        all_planes = get_all_planes()
    except Exception:
        st.error("Could not reach adsb.lol, press Calculate again")
        st.stop()
    if not all_planes:
        st.error("No planes found near Seattle right now")
        st.stop()
    target_norm = normalize_callsign(callsign)
    target_plane = None
    for p in all_planes:
        cs = str(p.get("flight", "")).strip().upper()
        if cs == target_norm:
            target_plane = p
            break
    if target_plane is None:
        st.error(f"Could not find {callsign} near Seattle - check it is in the air")
        st.stop()
    target_lat = target_plane.get("lat")
    target_lon = target_plane.get("lon")
    target_track = safe_num(target_plane.get("track"))
    if target_lat is None or target_lon is None:
        st.error("Your plane has no position right now")
        st.stop()
    brg_grify = bearing_to(target_lat, target_lon, GRIFY_LAT, GRIFY_LON)
    brg_vashn = bearing_to(target_lat, target_lon, VASHN_LAT, VASHN_LON)
    err_grify = heading_error(target_track, brg_grify)
    err_vashn = heading_error(target_track, brg_vashn)
    if err_grify < err_vashn:
        waypoint_lat, waypoint_lon, waypoint_name, waypoint_alt = GRIFY_LAT, GRIFY_LON, "GRIFY", GRIFY_ALT
    else:
        waypoint_lat, waypoint_lon, waypoint_name, waypoint_alt = VASHN_LAT, VASHN_LON, "VASHN", VASHN_ALT
    rows = []
    for p in all_planes:
        cs = str(p.get("flight", "")).strip().upper()
        if not cs:
            continue
        lat = p.get("lat")
        lon = p.get("lon")
        if lat is None or lon is None:
            continue
        speed = safe_num(p.get("gs"))
        alt = safe_num(p.get("alt_baro"))
        track = safe_num(p.get("track"))
        if speed < 100 or alt < 3000:
            continue
        brg_to_target_waypoint = bearing_to(lat, lon, waypoint_lat, waypoint_lon)
        err = heading_error(track, brg_to_target_waypoint)
        if err > 45:
            continue
        dist = haversine(lat, lon, waypoint_lat, waypoint_lon)
        if dist > 250:
            continue
        eta_min = (dist / speed) * 60
        rows.append({
            "callsign": cs,
            "dist": dist,
            "alt": alt,
            "speed": speed,
            "eta": eta_min,
            "is_target": cs == target_norm
        })
    rows = sorted(rows, key=lambda x: x["eta"])
    target_row = None
    target_idx = -1
    for i, r in enumerate(rows):
        if r["is_target"]:
            target_row = r
            target_idx = i
            break
    if target_row is None:
        st.error(f"Your plane is not pointing at {waypoint_name} within 45 degrees - it may not be going to SEA")
        st.stop()
    st.info(f"{target_norm}: {target_row['dist']:.1f} NM to {waypoint_name}, {target_row['alt']:.0f} ft, {target_row['speed']:.0f} kts, ETA {target_row['eta']:.1f} min")
    st.subheader(f"Sequence to {waypoint_name} - closest ETA first")
    for i, r in enumerate(rows[:10]):
        mark = " <-- YOU" if r["is_target"] else ""
        st.text(f"{i+1}. {r['callsign']} - {r['dist']:.1f} NM, {r['speed']:.0f} kts, ETA {r['eta']:.1f} min{mark}")
    if target_idx == 0:
        st.success(f"You are #1 in sequence to {waypoint_name}, no traffic ahead. Maintain speed.")
        st.stop()
    leader = rows[target_idx - 1]
    st.info(f"Traffic ahead of you: {leader['callsign']} - {leader['dist']:.1f} NM, {leader['speed']:.0f} kts, ETA {leader['eta']:.1f} min")
    time_gap_min = (spacing / leader["speed"]) * 60
    desired_eta = leader["eta"] + time_gap_min
    dist_target_hyp = (target_row["dist"] ** 2) + ((target_row["alt"] / 6076 - waypoint_alt / 6076) ** 2)
    dist_target_act = math.sqrt(dist_target_hyp)
    required_speed_act = dist_target_act / (desired_eta / 60)
    if required_speed_act > 453:
        st.warning(f"You are too close behind {leader['callsign']} to fix with speed alone. You will need vectors / S-turns.")
    else:
        st.success(f"Fly at {required_speed_act:.0f} knots to maintain {spacing} NM behind {leader['callsign']}")
    st.success(f"You arrive in {target_row['eta']:.1f} min, {leader['callsign']} arrives in {leader['eta']:.1f} min, desired gap is {time_gap_min:.1f} min")
    required_fpm = (target_row["alt"] - waypoint_alt) / desired_eta
    st.success(f"Required FPM to make {waypoint_name} at {waypoint_alt} ft: {required_fpm:,.0f} FPM")
    slot_error = abs(target_row["dist"] - (leader["dist"] + spacing))
    vectoring_needed = slot_error * 5
    fuel_saved = vectoring_needed * 13.1667
    estimated_trip_burn = total_trip_length / 395 * 13.1667 * 60
    pct = (fuel_saved / estimated_trip_burn * 100) if estimated_trip_burn > 0 else 0
    st.success(f"Saved {fuel_saved:.1f} gallons by using speed instead of vectors - {pct:.1f}% Saved")
