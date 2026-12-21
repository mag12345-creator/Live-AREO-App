import streamlit as st
import requests
import math
import re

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

def is_airliner(callsign, plane_type):
    if not re.match(r"^[A-Z]{3}\d{1,4}[A-Z]?$", callsign):
        return False
    if callsign.startswith("N"):
        return False
    ga_types = {"C172", "C152", "C182", "PA28", "PA32", "SR22", "BE36", "C208", "PC12", "TBM9", "LJ45", "GLEX", "GLF5", "GLF6", "CL60", "E55P", "C680", "C56X", "P28A", "C77R"}
    if plane_type and str(plane_type).upper() in ga_types:
        return False
    return True

def get_all_planes():
    url = "https://api.adsb.lol/v2/lat/47.6/lon/-122.3/dist/250"
    r = requests.get(url, timeout=10)
    return r.json().get("ac", [])

GRIFY_LAT = 47.769
GRIFY_LON = -122.402
GRIFY_ALT = 6000
VASHN_LAT = 47.841
VASHN_LON = -122.433
VASHN_ALT = 6000
SEA_LAT = 47.450
SEA_LON = -122.309
BFI_LAT = 47.530
BFI_LON = -122.302

if "ignored" not in st.session_state:
    st.session_state["ignored"] = set()
if "rows" not in st.session_state:
    st.session_state["rows"] = []

callsign = st.text_input("Your Aircraft Callsign")
force_include_text = st.text_input("This aircraft IS going to SEA - force it back in (ex: ASA123)")
spacing = st.number_input("Spacing Needed (NM)", value=5.0)

if st.button("Calculate"):
    st.session_state["ignored"] = set()
    try:
        all_planes = get_all_planes()
    except Exception:
        st.error("Could not reach adsb.lol, press Calculate again")
        st.stop()
    target_norm = normalize_callsign(callsign)
    force_set = set()
    for part in force_include_text.split(","):
        if part.strip():
            force_set.add(normalize_callsign(part.strip()))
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
    t_track = safe_num(target_plane.get("track"))
    if t_lat is None or t_lon is None:
        st.error("Your plane has no position right now")
        st.stop()
    if t_lat < SEA_LAT:
        waypoint_lat, waypoint_lon, waypoint_name, waypoint_alt = SEA_LAT, SEA_LON, "SEA South Arrival", 6000
    else:
        brg_g = bearing_to(t_lat, t_lon, GRIFY_LAT, GRIFY_LON)
        brg_v = bearing_to(t_lat, t_lon, VASHN_LAT, VASHN_LON)
        if heading_error(t_track, brg_g) < heading_error(t_track, brg_v):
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
        plane_type = p.get("t", "") or p.get("type", "")
        is_target = cs == target_norm
        is_forced = cs in force_set
        if is_target and speed < 80:
            continue
        if not is_target and not is_forced:
            if speed < 200:
                continue
            if not is_airliner(cs, plane_type):
                continue
        dist_sea = haversine(lat, lon, SEA_LAT, SEA_LON)
        if dist_sea > 250:
            continue
        dist_bfi = haversine(lat, lon, BFI_LAT, BFI_LON)
        if not is_target and not is_forced and dist_bfi < 20 and dist_bfi < dist_sea - 3:
            brg_bfi = bearing_to(lat, lon, BFI_LAT, BFI_LON)
            err_bfi = heading_error(track, brg_bfi)
            brg_sea = bearing_to(lat, lon, SEA_LAT, SEA_LON)
            err_sea = heading_error(track, brg_sea)
            if err_bfi < err_sea:
                continue
        dist_wp = haversine(lat, lon, waypoint_lat, waypoint_lon)
        brg_sea = bearing_to(lat, lon, SEA_LAT, SEA_LON)
        err_sea = heading_error(track, brg_sea)
        miss = dist_sea * math.sin(math.radians(err_sea))
        on_final = dist_sea < 30 and alt < 10000
        if not is_target and not is_forced and not on_final:
            if err_sea > 90:
                continue
            if miss > 60:
                continue
        eta = (dist_sea / speed) * 60 if speed > 0 else 999
        rows.append({"callsign": cs, "dist_sea": dist_sea, "dist_wp": dist_wp, "alt": alt, "speed": speed, "eta": eta, "is_target": is_target, "forced": is_forced, "on_final": on_final, "err": err_sea, "miss": miss, "type": plane_type})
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
        st.error("Your plane was X'd out - tap Undo")
        if st.button("Undo"):
            st.session_state["ignored"] = set()
            st.rerun()
    else:
        st.info(f"{target_norm}: {target_row['dist_sea']:.1f} NM to SEA, {target_row['alt']:.0f} ft, {target_row['speed']:.0f} kts, ETA {target_row['eta']:.1f} min")
        st.subheader("Sequence to SEA - airliners only - tap X to remove")
        for i, r in enumerate(rows[:15]):
            col1, col2 = st.columns([5, 1])
            with col1:
                mark = " <-- YOU" if r["is_target"] else ""
                st.text(f"{i+1}. {r['callsign']} [{r.get('type','')}] - {r['dist_sea']:.1f} NM, {r['speed']:.0f} kts, ETA {r['eta']:.1f} min{mark}")
            with col2:
                if not r["is_target"]:
                    if st.button("X", key=f"x_{r['callsign']}"):
                        st.session_state["ignored"].add(r["callsign"])
                        st.rerun()
        if target_idx == 0:
            st.success(f"You are #1, no traffic ahead.")
        else:
            leader = rows[target_idx - 1]
            st.info(f"Ahead: {leader['callsign']} - {leader['dist_sea']:.1f} NM, ETA {leader['eta']:.1f} min")
            time_gap = (spacing / leader["speed"]) * 60
            desired_eta = leader["eta"] + time_gap
            req = target_row["dist_sea"] / (desired_eta / 60)
            if req > 453:
                st.warning(f"Too close behind {leader['callsign']} for speed alone, need vectors.")
            else:
                st.success(f"Fly at {req:.0f} kts to stay {spacing} NM behind {leader['callsign']}")
        if ignored:
            if st.button("Undo - bring back X'd out"):
                st.session_state["ignored"] = set()
                st.rerun()
