import streamlit as st
import requests
import math
import re

st.markdown("<style>input{text-transform:uppercase}</style>", unsafe_allow_html=True)

def haversine(lat1, lon1, lat2, lon2):
    R = 3440.065
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

def safe_num(v):
    try:
        return float(v)
    except Exception:
        return 0

def normalize_callsign(raw):
    s = raw.strip().upper()
    mapping = {"AS": "ASA", "AA": "AAL", "DL": "DAL", "UA": "UAL", "WN": "SWA", "B6": "JBU", "NK": "NKS", "F9": "FFT", "HA": "HAL", "BA": "BAW"}
    for two, three in mapping.items():
        if s.startswith(two) and not s.startswith(three):
            rest = s[len(two):]
            if rest.isdigit():
                return three + rest
    return s

def get_all_planes():
    r = requests.get("https://api.adsb.lol/v2/lat/47.6/lon/-122.3/dist/250", timeout=10)
    return r.json().get("ac", [])

def get_route_one(callsign):
    try:
        r = requests.get(f"https://api.adsbdb.com/v0/callsign/{callsign}", timeout=4)
        if r.status_code != 200:
            return (callsign, {"origin": "", "dest": "?"})
        route = r.json().get("response", {}).get("flightroute", {}) or {}
        origin = route.get("origin", {}) or {}
        dest = route.get("destination", {}) or {}
        return (callsign, {"origin": origin.get("iata_code", "") or origin.get("icao_code", ""), "dest": dest.get("iata_code", "") or dest.get("icao_code", "")})
    except Exception:
        return (callsign, {"origin": "", "dest": "?"})

from concurrent.futures import ThreadPoolExecutor
def get_routes_all(callsigns):
    out = {}
    if not callsigns:
        return out
    with ThreadPoolExecutor(max_workers=15) as ex:
        for cs, route in ex.map(get_route_one, callsigns):
            out[cs] = route
    return out

GRIFY = (47.769, -122.402)
LORIE = (47.198, -122.313)
SEA = (47.450, -122.309)

callsign = st.text_input("Your Callsign").upper()
runway = st.selectbox("Runway", ["16", "34"])

if runway == "16":
    wp_lat, wp_lon, wp_name = GRIFY[0], GRIFY[1], "GRIFY"
else:
    wp_lat, wp_lon, wp_name = LORIE[0], LORIE[1], "LORIE"

if st.button("Calculate"):
    planes = get_all_planes()
    target_norm = normalize_callsign(callsign)
    rows = []
    for p in planes:
        cs = str(p.get("flight", "")).strip().upper()
        if not cs:
            continue
        lat = p.get("lat")
        lon = p.get("lon")
        if lat is None or lon is None:
            continue
        speed = safe_num(p.get("gs"))
        alt = safe_num(p.get("alt_baro"))
        plane_type = p.get("t", "") or p.get("type", "") or "?"
        dist_wp = haversine(lat, lon, wp_lat, wp_lon)
        dist_sea = haversine(lat, lon, SEA[0], SEA[1])
        if dist_wp > 100:
            continue
        rows.append({"callsign": cs, "type": plane_type, "dist_wp": dist_wp, "dist_sea": dist_sea, "speed": speed, "alt": alt, "is_target": cs == target_norm})
    routes = get_routes_all([r["callsign"] for r in rows])
    for r in rows:
        route = routes.get(r["callsign"], {})
        r["plan"] = f"{route.get('origin','?')} -> {route.get('dest','?')}"
    rows = sorted(rows, key=lambda x: x["dist_wp"])
    target_idx = -1
    for i, r in enumerate(rows):
        if r["is_target"]:
            target_idx = i
            break
    if target_idx == -1:
        st.error(f"Could not find {target_norm} in 100 NM of {wp_name}. It may be further out.")
    else:
        st.info(f"{target_norm}: #{target_idx+1} to {wp_name}, {rows[target_idx]['dist_wp']:.1f} NM to {wp_name}")
    st.subheader(f"ALL aircraft within 100 NM of {wp_name} - sorted by DIRECT DISTANCE TO {wp_name} - NO FILTERS")
    for i, r in enumerate(rows):
        mark = " <-- YOU" if r["is_target"] else ""
        st.text(f"{i+1}. {r['callsign']} [{r['type']}] {r['plan']} - {r['dist_wp']:.1f} NM to {wp_name}, {r['dist_sea']:.1f} NM to SEA, {r['speed']:.0f} kts, {r['alt']:.0f} ft{mark}")
