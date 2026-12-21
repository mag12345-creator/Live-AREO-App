import streamlit as st
import requests
def haversine(lat1, lon1, lat2, lon2):
    R = 3440.065
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

GRIFY_LAT = 47.769
GRIFY_LON = -122.402
VASHN_LAT = 47.841
VASHN_LON = -122.433

callsign_a = st.text_input("First Aircraft Callsign")
callsign_b = st.text_input("Second Aircraft Callsign")

if st.button("Calculate"):
    data = requests.get("https://opensky-network.org/api/states/all?lamin=45&lamax=49&lomin=-124&lomax=-117").json()
    callsign_a = None
    callsign_b = None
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
        lat_a = callsign_a[6]
        lon_a = callsign_a[5]
        lat_b = callsign_b[6]
        lon_b = callsign_b[5]
        heading_a = callsign_a[10]
        heading_b = callsign_b[10]
        if heading_a is not None and 135 <= heading_a <= 225:
            dist_a = haversine(lat_a, lon_a, GRIFY_LAT, GRIFY_LON)
        else:
            dist_a = haversine(lat_a, lon_a, VASHN_LAT, VASHN_LON)
        if heading_b is not None and 135 <= heading_b <= 225:
            dist_b = haversine(lat_b, lon_b, GRIFY_LAT, GRIFY_LON)
        else:
            dist_b = haversine(lat_b, lon_b, VASHN_LAT, VASHN_LON)
