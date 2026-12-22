import streamlit as st
import requests
import math
import re
from concurrent.futures import ThreadPoolExecutor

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

def is_airline_jet(callsign, plane_type):
    if not re.match(r"^[A-Z]{3}\d{1,4}[A-Z]?$", callsign):
        return False
    t = str(plane_type).upper().strip()
    if t in ("E75L", "E175", "E75", "E75S"):
        return True
    if t.startswith("B7") or t.startswith("B38") or t.startswith("B39") or t.startswith("B37"):
        return True
    if t.startswith("A31") or t.startswith("A32") or t.startswith("A33") or t.startswith("A34") or t.startswith("A35") or t.startswith("A38") or t.startswith("A19") or t.startswith("A20") or t.startswith("A21") or t.startswith("A22"):
        return True
    if t.startswith("E17") or t.startswith("E19"):
        return True
    if t.startswith("CRJ") or t.startswith("CR2") or t.startswith("CR7") or t.startswith("CR9"):
        return True
    return False

def get_all_planes():
    r = requests.get("https://api.adsb.lol/v2/lat/47.6/lon/-122.3/dist/250", timeout=10)
    return r.json().get("ac", [])

def get_route_one(callsign):
    try:
        r = requests.get(f"https://api.adsbdb.com/v0/callsign/{callsign}", timeout=4)
        if r.status_code != 200:
            return (callsign, {"origin": "", "dest": None})
        route = r.json().get("response", {}).get("flightroute", {}) or {}
        origin = route.get("origin", {}) or {}
        dest = route.get("destination", {}) or {}
        return (callsign, {"origin": origin.get("iata_code", "") or origin.get("icao_code", ""), "dest": dest.get("iata_code", "") or dest.get("icao_code", "")})
    except Exception:
        return (callsign, {"origin": "", "dest": None})

def get_routes_all(callsigns):
    out = {}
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
    prelim = []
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
        plane_type = p.get("t", "") or p.get("type", "")
        is_target = cs == target_norm
        if not is_target:
            if alt < 1500 and speed < 80:
                continue
            if not is_airline_jet(cs, plane_type):
                continue
        dist_wp = haversine(lat, lon, wp_lat, wp_lon)
        dist_sea = haversine(lat, lon, SEA[0], SEA[1])
        if dist_sea > 250 and dist_wp > 250:
            continue
        prelim.append({"callsign": cs, "type": plane_type, "dist_wp": dist_wp, "speed": speed, "alt": alt, "is_target": is_target})
    routes = get_routes_all([r["callsign"] for r in prelim])
    rows = []
    for r in prelim:
        route = routes.get(r["callsign"], {})
        dest = route.get("dest")
        origin = route.get("origin", "")
        if not r["is_target"] and dest and dest not in ("SEA", "KSEA"):
            continue
        if origin and dest:
            r["plan"] = f"{origin} -> {dest}"
        elif dest:
            r["plan"] = f"? -> {dest}"
        else:
            r["plan"] = "UNKNOWN"
        rows.append(r)
    rows = sorted(rows, key=lambda x: x["dist_wp"])
    st.subheader(f"Distance to {wp_name} - RWY {runway}")
    for i, r in enumerate(rows):
        mark = " <-- YOU" if r["is_target"] else ""
        st.text(f"{i+1}. {r['callsign']} [{r['type']}] {r['plan']} - {r['dist_wp']:.1f} NM to {wp_name}, {r['speed']:.0f} kts, {r['alt']:.0f} ft{mark}")
