import streamlit as st
import requests
import math
import re
import statistics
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

def safe_num(v):
    try:
        return float(v)
    except Exception:
        return 0

def normalize_callsign(raw):
    s = raw.strip().upper()
    mapping = {"AS": "ASA", "AA": "AAL", "DL": "DAL", "UA": "UAL", "WN": "SWA", "B6": "JBU", "NK": "NKS", "F9": "FFT", "HA": "HAL", "BA": "BAW", "VS": "VIR", "LH": "DLH", "AF": "AFR", "KL": "KLM", "EK": "UAE", "QR": "QTR", "SQ": "SIA", "CX": "CPA"}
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
    if not t or t == "?":
        return False
    turboprop = ("ATR", "DH8", "DHC8", "DHC6", "BE99", "BE20", "BE30", "BE35", "C208", "C206", "PC12", "PC6", "TBM", "P28", "C172", "C152", "C182", "PA28", "PA32", "PA34", "PA44", "PA46", "SR22", "SR20", "BE36", "BE58", "C77", "DA40", "DA42", "M20", "RV", "C150", "C170", "DHC2", "LA4", "H47", "R44", "B206", "AS50", "EC35")
    for p in turboprop:
        if t.startswith(p):
            return False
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
    if t.startswith("GLF") or t.startswith("GLEX") or t.startswith("GL5") or t.startswith("GL6") or t.startswith("CL6") or t.startswith("CL3") or t.startswith("LJ") or t.startswith("C68") or t.startswith("C56") or t.startswith("C55") or t.startswith("E55") or t.startswith("FA") or t.startswith("H25") or t.startswith("F2TH"):
        return True
    return False

def route_ends_in_sea(route_str):
    if not route_str:
        return False
    s = route_str.upper().replace(" ", "")
    if s == "UNKNOWN":
        return False
    last = s.split("-")[-1]
    return last in ("SEA", "KSEA")

def route_starts_in_sea(route_str):
    if not route_str:
        return False
    s = route_str.upper().replace(" ", "")
    if s == "UNKNOWN":
        return False
    first = s.split("-")[0]
    return first in ("SEA", "KSEA")

def min_speed_for_alt(alt):
    if alt >= 10000:
        return 250
    if alt >= 6000:
        return 230
    if alt >= 3000:
        return 210
    return 180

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

def auto_leg_radius(rows, wp_lat, wp_lon):
    candidates = []
    for r in rows:
        if r["is_target"]:
            continue
        dist_wp = r["dist_wp"]
        if dist_wp < 15 or dist_wp > 50:
            continue
        brg_wp = bearing_to(r["lat"], r["lon"], wp_lat, wp_lon)
        err = heading_error(r["track"], brg_wp)
        if err > 60:
            candidates.append(dist_wp)
    if len(candidates) >= 2:
        raw = statistics.median(candidates)
    elif len(candidates) == 1:
        raw = candidates[0]
    else:
        raw = 28.0
    capped = min(max(raw, 22.0), 32.0)
    return capped, len(candidates)

def point_merge_distance(lat, lon, wp_lat, wp_lon, leg_radius, leg_end_bearing):
    dist_wp = haversine(lat, lon, wp_lat, wp_lon)
    if dist_wp < leg_radius - 5:
        return dist_wp, "DIRECT TO MERGE"
    if dist_wp > leg_radius + 10:
        return dist_wp, "OUTSIDE - TO LEG"
    brg_from_wp = bearing_to(wp_lat, wp_lon, lat, lon)
    angle_to_end = abs(brg_from_wp - leg_end_bearing)
    if angle_to_end > 180:
        angle_to_end = 360 - angle_to_end
    arc_remaining = math.radians(angle_to_end) * leg_radius
    return arc_remaining + leg_radius, "ON LEG"

def has_passed_merge(lat, lon, track, wp_lat, wp_lon, runway, pm_state):
    if pm_state != "DIRECT TO MERGE":
        return False
    lon_close = abs(lon - wp_lon) < 0.15
    if not lon_close:
        return False
    if runway == "16":
        return lat < wp_lat and 150 <= track <= 210
    else:
        return lat > wp_lat and (track >= 330 or track <= 30)

def get_all_planes():
    urls = [
        "https://api.adsb.lol/v2/lat/47.6/lon/-122.3/dist/250",
        "https://api.adsb.lol/v2/lat/49.0/lon/-122.3/dist/250",
        "https://api.adsb.lol/v2/lat/46.0/lon/-122.3/dist/250",
    ]
    seen = {}
    for url in urls:
        for attempt in range(2):
            try:
                r = requests.get(url, timeout=15)
                if r.status_code != 200:
                    continue
                for p in r.json().get("ac", []):
                    key = p.get("hex") or str(p.get("flight", "")).strip().upper()
                    if key and key not in seen:
                        seen[key] = p
                break
            except Exception:
                continue
    if not seen:
        raise Exception("no data from adsb.lol")
    return list(seen.values())

def get_route_string_one(args):
    callsign, lat, lon = args
    route_str = None
    # BUG FIX: VRS uses 3-letter ICAO, not 2 letters. ASA, not AS.
    try:
        url = f"https://vrs-standing-data.adsb.lol/routes/{callsign[:3]}/{callsign}.json"
        r = requests.get(url, timeout=6)
        if r.status_code == 200:
            data = r.json()
            origin = data.get("origin", "") or data.get("from", "")
            dest = data.get("destination", "") or data.get("to", "")
            if origin and dest:
                route_str = f"{origin}-{dest}"
            else:
                codes_raw = data.get("_airport_codes_iata") or data.get("route") or ""
                codes = [c.strip() for c in str(codes_raw).upper().replace(" ", "").split("-") if c.strip()]
                if len(codes) >= 2:
                    route_str = f"{codes[-2]}-{codes[-1]}"
                elif codes:
                    route_str = codes[0]
    except Exception:
        pass
    if not route_str:
        try:
            r = requests.get(f"https://api.adsbdb.com/v0/callsign/{callsign}", timeout=6)
            if r.status_code == 200:
                route = r.json().get("response", {}).get("flightroute", {}) or {}
                o = route.get("origin", {}) or {}
                d = route.get("destination", {}) or {}
                origin = o.get("iata_code", "") or o.get("icao_code", "")
                dest = d.get("iata_code", "") or d.get("icao_code", "")
                if origin and dest:
                    route_str = f"{origin}-{dest}"
        except Exception:
            pass
    return (callsign, {"route_str": route_str or "UNKNOWN"})

def get_routes_all(rows):
    out = {}
    if not rows:
        return out
    args = [(r["callsign"], r["lat"], r["lon"]) for r in rows]
    with ThreadPoolExecutor(max_workers=15) as ex:
        for cs, route in ex.map(get_route_string_one, args):
            out[cs] = route
    return out

SEA_LAT, SEA_LON = 47.450, -122.309
GRIFY_LAT, GRIFY_LON, GRIFY_ALT, GRIFY_SPEED = 47.769, -122.402, 6000, 210
LORIE_LAT, LORIE_LON, LORIE_ALT, LORIE_SPEED = 47.198, -122.313, 5000, 210

callsign = st.text_input("Your Aircraft Callsign").upper()
runway = st.selectbox("Landing Runway", ["16", "34"])
spacing = st.number_input("Spacing Needed (NM)", value=5.0)

if runway == "16":
    wp_lat, wp_lon, wp_name, wp_alt, wp_speed = GRIFY_LAT, GRIFY_LON, "GRIFY", GRIFY_ALT, GRIFY_SPEED
    leg_end_bearing = 180
else:
    wp_lat, wp_lon, wp_name, wp_alt, wp_speed = LORIE_LAT, LORIE_LON, "LORIE", LORIE_ALT, LORIE_SPEED
    leg_end_bearing = 0

wp_to_sea = haversine(wp_lat, wp_lon, SEA_LAT, SEA_LON)
st.info(f"Landing RWY {runway} - Merge Point {wp_name} to SEA {wp_to_sea:.1f} NM - {wp_name} {wp_alt} ft at {wp_speed} kts - 400 mile radius - Leg radius auto 22-32 NM - Airline jets only, 5500 ft+, route MUST end in SEA, departures from SEA out")

if st.button("Calculate"):
    try:
        all_planes = get_all_planes()
    except Exception:
        st.error("Could not reach adsb.lol - got 0 planes. Check wifi, then press Calculate again")
        st.stop()
    target_norm = normalize_callsign(callsign)
    target_plane = None
    for p in all_planes:
        if str(p.get("flight", "")).strip().upper() == target_norm:
            target_plane = p
            break
    if target_plane is None:
        st.error(f"Could not find {target_norm} within 400 miles - found {len(all_planes)} planes total")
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
        plane_type = p.get("t", "") or p.get("type", "") or "?"
        is_target = cs == target_norm
        if not is_target:
            if alt < 5500:
                continue
            if not is_airline_jet(cs, plane_type):
                continue
        dist_sea = haversine(lat, lon, SEA_LAT, SEA_LON)
        dist_wp = haversine(lat, lon, wp_lat, wp_lon)
        if dist_wp > 400:
            continue
        prelim.append({"callsign": cs, "lat": lat, "lon": lon, "track": track, "dist_sea": dist_sea, "dist_wp": dist_wp, "alt": alt, "speed": speed, "is_target": is_target, "type": plane_type})
    leg_radius, n_leg = auto_leg_radius(prelim, wp_lat, wp_lon)
    st.info(f"Auto leg radius: {leg_radius:.1f} NM from {n_leg} plane(s) on the leg - capped 22 to 32 NM, if 0, using 28 NM default")
    for r in prelim:
        pm_dist, pm_state = point_merge_distance(r["lat"], r["lon"], wp_lat, wp_lon, leg_radius, leg_end_bearing)
        r["pm_dist"] = pm_dist
        r["pm_state"] = pm_state
        r["passed"] = has_passed_merge(r["lat"], r["lon"], r["track"], wp_lat, wp_lon, runway, pm_state)
        r["sort_dist"] = pm_dist
        r["eta_wp"] = realistic_eta_min(pm_dist, r["speed"])
        r["err_wp"] = heading_error(r["track"], bearing_to(r["lat"], r["lon"], wp_lat, wp_lon))
        r["err_sea"] = heading_error(r["track"], bearing_to(r["lat"], r["lon"], SEA_LAT, SEA_LON))
    routes = get_routes_all(prelim)
    rows = []
    passed_rows = []
    for r in prelim:
        route = routes.get(r["callsign"], {})
        route_str = route.get("route_str", "UNKNOWN")
        if r["is_target"]:
            r["plan"] = route_str
            if r["passed"]:
                passed_rows.append(r)
            else:
                rows.append(r)
            continue
        if route_starts_in_sea(route_str):
            continue
        if route_ends_in_sea(route_str):
            r["plan"] = route_str
            if r["passed"]:
                passed_rows.append(r)
            else:
                rows.append(r)
            continue
        # BUG FIX 2: UNKNOWN no longer drops the plane.
        # If the lookup failed, keep it if it is heading to SEA and within 400 NM.
        # It gets tagged UNKNOWN, it does not disappear.
        if route_str == "UNKNOWN":
            if r["err_sea"] < 90:
                r["plan"] = "UNKNOWN - kept, heading to SEA"
                if r["passed"]:
                    passed_rows.append(r)
                else:
                    rows.append(r)
                continue
            else:
                continue
        continue
    rows = sorted(rows, key=lambda x: x["sort_dist"])
    target_row = None
    target_idx = -1
    for i, r in enumerate(rows):
        if r["is_target"]:
            target_row = r
            target_idx = i
            break
    if target_row is None:
        if any(r["is_target"] for r in passed_rows):
            st.success("You already passed GRIFY / LORIE going directly south / north, you are on final to SEA. No more sequencing to the merge point.")
            st.stop()
        st.error("Your plane is not in the sequence")
        st.stop()
    st.info(f"{target_norm}: #{target_idx+1} to {wp_name}, Point Merge {target_row['pm_dist']:.1f} NM to {wp_name} ({target_row['pm_state']}, direct {target_row['dist_wp']:.1f} NM), {target_row['alt']:.0f} ft, {target_row['speed']:.0f} kts, ETA {target_row['eta_wp']:.1f} min")
    st.info(f"Your flight plan: {target_row.get('plan','UNKNOWN')} - actual route string")
    st.subheader(f"Sequence to {wp_name} (RWY {runway}) - Arrivals to SEA only, departures from SEA out, passed planes not counted")
    for i, r in enumerate(rows[:50]):
        mark = " <-- YOU" if r["is_target"] else ""
        st.text(f"{i+1}. {r['callsign']} [{r.get('type','')}] {r.get('plan','')} - PM {r['pm_dist']:.1f} NM to {wp_name} [{r['pm_state']}, direct {r['dist_wp']:.1f} NM], {r['speed']:.0f} kts, {r['alt']:.0f} ft, ETA {r['eta_wp']:.1f} min{mark}")
    if passed_rows:
        st.text(f"Already passed {wp_name} going directly south / north, on final, not counted in sequence: {', '.join([p['callsign'] for p in passed_rows])}")
    if target_idx == 0:
        st.success(f"You are #1 to {wp_name}, no traffic ahead. Maintain speed.")
    else:
        leader = rows[target_idx - 1]
        gap = abs(target_row["sort_dist"] - leader["sort_dist"])
        eta_gap = target_row["eta_wp"] - leader["eta_wp"]
        time_gap_needed = (spacing / max(120, leader["speed"])) * 60
        st.info(f"Ahead of you: {leader['callsign']} {leader.get('plan','')} - PM {leader['pm_dist']:.1f} NM to {wp_name} [{leader['pm_state']}], {leader['speed']:.0f} kts, ETA {leader['eta_wp']:.1f} min")
        st.info(f"Gap to leader: {gap:.1f} NM Point Merge, need {spacing} NM - ETA gap {eta_gap:.1f} min, need {time_gap_needed:.1f} min")
        is_break = gap > 30 or eta_gap > 8
        if is_break:
            st.success(f"Break in sequence - {leader['callsign']} is {gap:.1f} NM / {eta_gap:.1f} min ahead. You are in the gap. Maintain speed, do NOT speed up to catch up, and ignore anyone behind you.")
        elif gap >= spacing and eta_gap >= time_gap_needed:
            st.success(f"You are {gap:.1f} NM behind {leader['callsign']}, already spaced. Maintain speed.")
        else:
            desired_eta = leader["eta_wp"] + time_gap_needed
            req = target_row["pm_dist"] / (desired_eta / 60) if desired_eta > 0 else 453
            min_spd = min_speed_for_alt(target_row["alt"])
            if req < min_spd:
                st.warning(f"To stay {spacing} NM behind {leader['callsign']} you would need {req:.0f} kts, but at {target_row['alt']:.0f} ft minimum clean is {min_spd} kts. Do NOT slow to {req:.0f} kts up here - need vectors / stay on leg longer, speed alone will not fix it.")
            elif req > 453 or req > target_row["speed"]:
                st.warning(f"You will catch {leader['callsign']} before {wp_name} - need vectors / stay on leg longer, speed alone will not fix it.")
            else:
                st.success(f"Fly at {req:.0f} kts to stay {spacing} NM behind {leader['callsign']} to {wp_name} - this is only for the plane ahead, never for anyone behind you.")
