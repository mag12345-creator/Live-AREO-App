import streamlit as st
import requests

callsign_a = st.text_input("First Aircraft Callsign")
callsign_b = st.text_input("Second Aircraft Callsign")

if st.button("Calculate"):
    data = requests.get("https://opensky-network.org/api/states/all?lamin=45&lamax=49&lomin=-124&lomax=-117").json()
    plane_a = None
    plane_b = None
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
        lat_a = plane_a[6]
        lon_a = plane_a[5]
        lat_b = plane_b[6]
        lon_b = plane_b[5]
