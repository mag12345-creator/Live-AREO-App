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
    data = requests.get("https://opensky-network.org/api/states/all?lamin=45&lamax=49&lomin=-124&lomax=-117").json()
    plane_a = None
    plane_b = None
    for state in data["states"]:
        if state[1] is None:
            continue
        if state[1].strip().upper() == callsign_a.strip().upper():
            dist_a_hyp=(alt_a-targ_alt_a)**2+dist_a**2
            dist_a_act=math.sqrt(dist_a_hyp)
            dist_b_hyp=(alt_b-targ_alt_b)**2+dist_b**2
            dist_b_act=math.sqrt(dist_b_hyp)
