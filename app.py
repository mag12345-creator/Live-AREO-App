import streamlit as st
import requests
import math
import re
from concurrent.futures import ThreadPoolExecutor

st.markdown("<style>input{text-transform:uppercase}</style>", unsafe_allow_html=True)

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
    mapping = {"AS": "ASA", "AA": "AAL", "DL": "DAL", "UA": "UAL", "WN": "SWA", "B6": "JBU", "NK": "NKS", "F9": "FFT", "HA": "HAL"}
    for two, three in mapping.items():
        if s.startswith(two) and not s.startswith(three):
            rest = s[len(two):]
            if rest.isdigit():
                return three + rest
    return s

def is_jet(plane_type):
    t = str(plane_type).upper().strip()
    if not t:
        return True
    prop_prefixes = ("C172", "C152", "C182", "C208", "PA28", "PA32", "PA34", "PA44", "SR22", "SR20", "BE36", "BE58", "PC12", "PC6", "TBM", "P28", "C77", "DA40", "DA42", "M20", "RV", "C150", "C170")
    for p in prop_prefixes:
        if t.startswith(p):
            return False
    return True

def realistic_eta_min(dist, speed):
    if dist > 100:
        avg = min(speed, 320)
    elif dist > 50:
        avg = min(speed, 280)
    elif dist > 25:
        avg = min(speed, 230)
    else:
        avg = min(speed, 180)
    if avg < 100:
        avg = 100
    return (dist / avg) * 60 * 1.25

def get_all_planes():
    url = "https://api.adsb.lol/v2/lat/47.6/lon/-122.3/dist/250"
    r = requests.get(url, timeout=10)
    return r.json().get("ac", [])

def get_dest_one(callsign):
    for attempt in range(2):
        try:
            r = requests.get(f"https://api.adsbdb.com/v0/callsign/{callsign}", timeout=4)
            if r.status_code != 200:
                continue
            data = r.json()
            route = data.get("response", {}).get("flightroute", {})
            dest = route.get("destination", {})
            return (callsign, dest.get("iata_code", "") or dest.get("icao_code", ""))
        except Exception:
            continue
    return (callsign, None)

def get_dests_all(callsigns):
    out = {}
    if not callsigns:
        return out
    with ThreadPoolExecutor(max_workers=15) as ex:
        for cs, dest in ex.map(get_dest_one, callsigns):
            out[cs] = dest
    return out

GRIFY_LAT = 47.769
GRIFY_LON = -122.402
GRIFY_ALT = 6000
GRIFY_SPEED = 210
LORIE_LAT = 47.198
LORIE_LON = -122.313
LORIE_ALT = 5000
LORIE_SPEED = 210
SEA_LAT = 47.450
SEA_LON = -122.309

callsign = st.text_input("Your Aircraft Callsign").upper()
runway = st.selectbox("Landing Runway", ["16", "34"])
spacing = st.number_input("Spacing Needed (NM)", value=5.0)
show_debug = st.checkbox("Show ALL aircraft from adsb.lol + why dropped", value=False)

if runway == "16":
    waypoint_lat, waypoint_lon, waypoint_name, waypoint_alt, waypoint_speed = GRIFY_LAT, GRIFY_LON, "GRIFY", GRIFY_ALT, GRIFY_SPEED
else:
    waypoint_lat, waypoint_lon, waypoint_name, waypoint_alt, waypoint_speed = LORIE_LAT, LORIE_LON, "LORIE", LORIE_ALT, LORIE_SPEED

wp_to_sea = haversine(waypoint_lat, waypoint_lon, SEA_LAT, SEA_LON)
st.info(f"Landing RWY {runway} - measuring to {waypoint_name} - {waypoint_alt} ft at {waypoint_speed} kts - {waypoint_name} to SEA is {wp_to_sea:.1f} NM")

if st.button("Calculate"):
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
        st.error(f"Could not find {callsign} - found {len(all_planes)} planes within 250 NM")
        st.stop()
    t_lat = target_plane.get("lat")
    t_lon = target_plane.get("lon")
    if t_lat is None or t_lon is None:
        st.error("Your plane has no position right now")
        st.stop()
    prelim = []
    debug_lines = []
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
        plane_type = p.get("t", "") or p.get("type", "")
        is_target = cs == target_norm
        dist_sea = haversine(lat, lon, SEA_LAT, SEA_LON)
        dist_wp = haversine(lat, lon, waypoint_lat, waypoint_lon)
        if dist_sea > 250 and dist_wp > 250:
            debug_lines.append(f"DROP {cs} - too far {dist_sea:.0f} NM")
            continue
        if not is_target:
            if alt < 1500 and speed < 80:
                debug_lines.append(f"DROP {cs} - on ground alt {alt:.0f} spd {speed:.0f}")
                continue
            if not is_jet(plane_type):
                debug_lines.append(f"DROP {cs} [{plane_type}] - not jet")
                continue
        if runway == "16":
            is_on_arrival_side = lat > waypoint_lat
        else:
            is_on_arrival_side = lat < waypoint_lat
        if is_on_arrival_side:
            route_dist = dist_wp + wp_to_sea
        else:
            route_dist = dist_sea
        eta = realistic_eta_min(route_dist, speed)
        prelim.append({"callsign": cs, "dist_sea": dist_sea, "dist_wp": dist_wp, "route_dist": route_dist, "alt": alt, "speed": speed, "eta": eta, "is_target": is_target, "type": plane_type, "lat": lat})
    check_callsigns = [r["callsign"] for r in prelim if not r["is_target"]]
    dest_map = get_dests_all(check_callsigns)
    rows = []
    for r in prelim:
        if r["is_target"]:
            r["dest"] = "KSEA"
            rows.append(r)
            continue
        dest = dest_map.get(r["callsign"])
        if dest and dest not in ("SEA", "KSEA"):
            debug_lines.append(f"DROP {r['callsign']} - dest {dest} not KSEA")
            continue
        r["dest"] = dest if dest else "UNKNOWN - kept"
        rows.append(r)
    rows = sorted(rows, key=lambda x: x["route_dist"])
    target_row = None
    target_idx = -1
    for i, r in enumerate(rows):
        if r["is_target"]:
            target_row = r
            target_idx = i
            break
    if target_row is None:
        st.error("Your plane is not in the sequence")
        st.stop()
    st.info(f"{target_norm}: #{target_idx+1} in line, route {target_row['route_dist']:.1f} NM to landing via {waypoint_name}, {target_row['dist_wp']:.1f} NM to {waypoint_name}, {target_row['alt']:.0f} ft, {target_row['speed']:.0f} kts, ETA {target_row['eta']:.1f} min")
    st.subheader(f"Sequence to {waypoint_name} (RWY {runway}) - jets to KSEA only, sorted by ROUTE distance")
    for i, r in enumerate(rows[:20]):
        mark = " <-- YOU" if r["is_target"] else ""
        st.text(f"{i+1}. {r['callsign']} [{r.get('type','')}] -> {r.get('dest','?')} - route {r['route_dist']:.1f} NM, {r['dist_wp']:.1f} NM to {waypoint_name}, {r['speed']:.0f} kts, ETA {r['eta']:.1f} min{mark}")
    if target_idx == 0:
        st.success(f"You are #1 to {waypoint_name}, no traffic ahead. Maintain speed.")
    else:
        leader = rows[target_idx - 1]
        st.info(f"Ahead of you: {leader['callsign']} -> {leader.get('dest','?')} - route {leader['route_dist']:.1f} NM, {leader['speed']:.0f} kts")
        st.info(f"Gap to leader: {target_row['route_dist'] - leader['route_dist']:.1f} NM, need {spacing} NM")
        time_gap = (spacing / max(120, leader["speed"])) * 60
        desired_eta = leader["eta"] + time_gap
        req = target_row["route_dist"] / (desired_eta / 60)
        if req > 453:
            st.warning(f"Too close behind {leader['callsign']} for speed alone, need vectors.")
        else:
            st.success(f"Fly at {req:.0f} kts to stay {spacing} NM behind {leader['callsign']} to {waypoint_name}")
    if show_debug:
        st.subheader("DEBUG - all aircraft, why dropped")
        for d in sorted(debug_lines):
            st.text(d)
        st.text(f"Total from adsb.lol: {len(all_planes)}, prelim kept: {len(prelim)}, final rows: {len(rows)}")
