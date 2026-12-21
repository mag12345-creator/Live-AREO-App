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
    mapping = {"AS": "ASA", "AA": "AAL", "DL": "DAL", "UA": "UAL", "WN": "SWA", "B6": "JBU", "NK": "NKS", "F9": "FFT", "HA": "HAL"}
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
SEA_LAT = 47.450
SEA_LON = -122.309

if "ignored" not in st.session_state:
    st.session_state["ignored"] = set()
if "rows" not in st.session_state:
    st.session_state["rows"] = []

callsign = st.text_input("Your Aircraft Callsign")
spacing = st.number_input("Spacing Needed (NM)", value=5.0)
total_trip_length = st.number_input("Total Trip Length (NM)", value=400.0)

if st.button("Calculate"):
    st.session_state["ignored"] = set()
    try:
        all_planes = get_all_planes()
    except Exception:
        st.error("Could not reach adsb.lol, press Calculate again")
        st.stop()
    target_norm = normalize_callsign(callsign)
    target_plane = None
    for p in all_planes:
        if str(p.get("flight", "")).strip().upper() == target_norm:
            target_plane = p
            break
    if target_plane is None:
        st.error(f"Could not find {callsign} near Seattle")
        st.stop()
    t_lat = target_plane.get("lat")
    t_lon = target_plane.get("lon")
    t_track = safe_num(target_plane.get("track"))
    brg_g = bearing_to(t_lat, t_lon, GRIFY_LAT, GRIFY_LON)
    brg_v = bearing_to(t_lat, t_lon, VASHN_LAT, VASHN_LON)
    err_g = heading_error(t_track, brg_g)
    err_v = heading_error(t_track, brg_v)
    if err_g < err_v:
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
        is_target = cs == target_norm
        if speed < 200 and not is_target:
            continue
        if speed < 80 and is_target:
            continue
        dist_sea = haversine(lat, lon, SEA_LAT, SEA_LON)
        if dist_sea > 250:
            continue
        dist_wp = haversine(lat, lon, waypoint_lat, waypoint_lon)
        brg_sea = bearing_to(lat, lon, SEA_LAT, SEA_LON)
        err_sea = heading_error(track, brg_sea)
        miss_distance = dist_sea * math.sin(math.radians(err_sea))
        on_final = dist_sea < 30 and alt < 10000
        if not on_final:
            if err_sea > 45:
                continue
            if miss_distance > 20:
                continue
            if alt < 2000:
                continue
        eta_sea = (dist_sea / speed) * 60
        rows.append({"callsign": cs, "dist_sea": dist_sea, "dist_wp": dist_wp, "alt": alt, "speed": speed, "eta": eta_sea, "is_target": is_target, "on_final": on_final})
    st.session_state["rows"] = rows
    st.session_state["target_norm"] = target_norm
    st.session_state["waypoint_name"] = waypoint_name
    st.session_state["waypoint_alt"] = waypoint_alt

if st.session_state["rows"]:
    target_norm = st.session_state["target_norm"]
    waypoint_name = st.session_state["waypoint_name"]
    waypoint_alt = st.session_state["waypoint_alt"]
    ignored = st.session_state["ignored"]
    rows = [r for r in st.session_state["rows"] if r["callsign"] not in ignored]
    rows = sorted(rows, key=lambda x: x["eta"])
    target_row = None
    target_idx = -1
    for i, r in enumerate(rows):
        if r["is_target"]:
            target_row = r
            target_idx = i
            break
    if target_row is None:
        st.error("Your plane was X'd out or is not heading to SEA")
    else:
        st.info(f"{target_norm}: {target_row['dist_sea']:.1f} NM to SEA, {target_row['dist_wp']:.1f} NM to {waypoint_name}, {target_row['alt']:.0f} ft, {target_row['speed']:.0f} kts, ETA to SEA {target_row['eta']:.1f} min")
        st.subheader("Sequence to SEA - tap X to remove")
        for i, r in enumerate(rows[:15]):
            col1, col2 = st.columns([5, 1])
            with col1:
                mark = " <-- YOU" if r["is_target"] else ""
                final_mark = " [FINAL]" if r["on_final"] else ""
                st.text(f"{i+1}. {r['callsign']} - {r['dist_sea']:.1f} NM, {r['speed']:.0f} kts, ETA {r['eta']:.1f} min{final_mark}{mark}")
            with col2:
                if not r["is_target"]:
                    if st.button("X", key=f"x_{r['callsign']}"):
                        st.session_state["ignored"].add(r["callsign"])
                        st.rerun()
        if target_idx == 0:
            st.success(f"You are #1 in sequence to SEA, no traffic ahead. Maintain speed.")
        else:
            leader = rows[target_idx - 1]
            st.info(f"Traffic directly ahead of you: {leader['callsign']} - {leader['dist_sea']:.1f} NM to SEA, {leader['speed']:.0f} kts, ETA {leader['eta']:.1f} min")
            time_gap_min = (spacing / leader["speed"]) * 60
            desired_eta = leader["eta"] + time_gap_min
            required_speed = target_row["dist_sea"] / (desired_eta / 60)
            if required_speed > 453:
                st.warning(f"You are too close behind {leader['callsign']} to fix with speed alone. You will need vectors / S-turns.")
            else:
                st.success(f"Fly at {required_speed:.0f} knots to maintain {spacing} NM behind {leader['callsign']}")
            st.success(f"You arrive SEA in {target_row['eta']:.1f} min, {leader['callsign']} arrives in {leader['eta']:.1f} min, desired gap is {time_gap_min:.1f} min")
            required_fpm = (target_row["alt"] - waypoint_alt) / max(1, desired_eta - (target_row["dist_sea"] - target_row["dist_wp"]) / max(1, target_row["speed"]) * 60)
            st.success(f"Required FPM to make {waypoint_name} at {waypoint_alt} ft: {required_fpm:,.0f} FPM")
        if ignored:
            if st.button("Undo - bring back X'd out aircraft"):
                st.session_state["ignored"] = set()
                st.rerun()
