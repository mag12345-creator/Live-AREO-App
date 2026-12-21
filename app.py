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

def is_allowed_airliner(callsign, plane_type):
    if not re.match(r"^[A-Z]{3}\d{1,4}[A-Z]?$", callsign):
        return False
    t = str(plane_type).upper().strip()
    if not t:
        return True
    if t in ("E75L", "E175", "E75", "E75S"):
        return True
    banned = ("E170", "E135", "E140", "E145", "E190", "E195", "CRJ", "CR2", "CR7", "CR9", "GLF", "GLEX", "GL5", "GL6", "GL7", "CL6", "CL3", "LJ", "C68", "C56", "C55", "E55", "FA", "H25", "C17", "C18", "C20", "PA", "SR2", "BE", "PC1", "TBM", "P28")
    for b in banned:
        if t.startswith(b):
            return False
    if t.startswith("B7") or t.startswith("B38") or t.startswith("B39") or t.startswith("B37"):
        return True
    if t.startswith("A31") or t.startswith("A32") or t.startswith("A33") or t.startswith("A34") or t.startswith("A35") or t.startswith("A38") or t.startswith("A19") or t.startswith("A20") or t.startswith("A21") or t.startswith("A22"):
        return True
    return False

def is_between_waypoints(lat, lon):
    lat_min = min(GRIFY_LAT, LORIE_LAT)
    lat_max = max(GRIFY_LAT, LORIE_LAT)
    lon_min = min(GRIFY_LON, LORIE_LON)
    lon_max = max(GRIFY_LON, LORIE_LON)
    return lat_min <= lat <= lat_max and lon_min <= lon <= lon_max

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
    try:
        r = requests.get(f"https://api.adsbdb.com/v0/callsign/{callsign}", timeout=3)
        if r.status_code != 200:
            return (callsign, None)
        data = r.json()
        route = data.get("response", {}).get("flightroute", {})
        dest = route.get("destination", {})
        return (callsign, dest.get("iata_code", "") or dest.get("icao_code", ""))
    except Exception:
        return (callsign, None)

def get_dests_all(callsigns):
    out = {}
    if not callsigns:
        return out
    with ThreadPoolExecutor(max_workers=30) as ex:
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
BFI_LAT = 47.530
BFI_LON = -122.302

callsign = st.text_input("Your Aircraft Callsign").upper()
runway = st.selectbox("Landing Runway", ["16", "34"])
spacing = st.number_input("Spacing Needed (NM)", value=5.0)

if runway == "16":
    waypoint_lat, waypoint_lon, waypoint_name, waypoint_alt, waypoint_speed = GRIFY_LAT, GRIFY_LON, "GRIFY", GRIFY_ALT, GRIFY_SPEED
else:
    waypoint_lat, waypoint_lon, waypoint_name, waypoint_alt, waypoint_speed = LORIE_LAT, LORIE_LON, "LORIE", LORIE_ALT, LORIE_SPEED

st.info(f"Landing RWY {runway} - measuring to {waypoint_name} - {waypoint_alt} ft at {waypoint_speed} kts")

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
        if is_target and speed < 80:
            continue
        dist_sea = haversine(lat, lon, SEA_LAT, SEA_LON)
        dist_wp = haversine(lat, lon, waypoint_lat, waypoint_lon)
        if dist_sea > 250 and dist_wp > 250:
            continue
        if not is_target:
            if speed <= 130:
                continue
            if not is_allowed_airliner(cs, plane_type):
                continue
            if is_between_waypoints(lat, lon):
                continue
        dist_bfi = haversine(lat, lon, BFI_LAT, BFI_LON)
        if not is_target and dist_bfi < 20 and dist_bfi < dist_sea - 3:
            brg_bfi = bearing_to(lat, lon, BFI_LAT, BFI_LON)
            err_bfi = heading_error(track, brg_bfi)
            brg_sea = bearing_to(lat, lon, SEA_LAT, SEA_LON)
            if err_bfi < heading_error(track, brg_sea):
                continue
        brg_wp = bearing_to(lat, lon, waypoint_lat, waypoint_lon)
        err_wp = heading_error(track, brg_wp)
        miss = dist_wp * math.sin(math.radians(err_wp))
        on_final = dist_sea < 30 and alt < 10000
        if not is_target and not on_final:
            if err_wp > 90:
                continue
            if miss > 60:
                continue
        eta = realistic_eta_min(dist_wp, speed)
        prelim.append({"callsign": cs, "dist_sea": dist_sea, "dist_wp": dist_wp, "alt": alt, "speed": speed, "eta": eta, "is_target": is_target, "on_final": on_final, "type": plane_type})
    check_callsigns = [r["callsign"] for r in prelim if not r["is_target"]]
    dest_map = get_dests_all(check_callsigns)
    rows = []
    for r in prelim:
        if r["is_target"]:
            r["dest"] = "SEA"
            rows.append(r)
            continue
        dest = dest_map.get(r["callsign"])
        if dest not in ("SEA", "KSEA"):
            continue
        r["dest"] = dest
        rows.append(r)
    rows = sorted(rows, key=lambda x: x["dist_wp"])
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
    st.info(f"{target_norm}: #{target_idx+1} in line to {waypoint_name}, {target_row['dist_wp']:.1f} NM to {waypoint_name}, {target_row['alt']:.0f} ft, {target_row['speed']:.0f} kts, ETA to {waypoint_name} {target_row['eta']:.1f} min")
    st.subheader(f"Sequence to {waypoint_name} (RWY {runway}) - sorted by DISTANCE, ONLY SEA arrivals")
    for i, r in enumerate(rows[:15]):
        mark = " <-- YOU" if r["is_target"] else ""
        st.text(f"{i+1}. {r['callsign']} [{r.get('type','')}] -> SEA - {r['dist_wp']:.1f} NM to {waypoint_name}, {r['speed']:.0f} kts, ETA {r['eta']:.1f} min{mark}")
    if target_idx == 0:
        st.success(f"You are #1 to {waypoint_name}, no traffic ahead. Maintain speed.")
    else:
        leader = rows[target_idx - 1]
        st.info(f"Ahead of you: {leader['callsign']} -> SEA - {leader['dist_wp']:.1f} NM to {waypoint_name}, {leader['speed']:.0f} kts")
        st.info(f"Gap to leader: {target_row['dist_wp'] - leader['dist_wp']:.1f} NM, need {spacing} NM")
        time_gap = (spacing / max(120, leader["speed"])) * 60
        desired_eta = leader["eta"] + time_gap
        req = target_row["dist_wp"] / (desired_eta / 60)
        if req > 453:
            st.warning(f"Too close behind {leader['callsign']} for speed alone, need vectors.")
        else:
            st.success(f"Fly at {req:.0f} kts to stay {spacing} NM behind {leader['callsign']} to {waypoint_name}")
