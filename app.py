import streamlit as st
import math

callsign_a=st.text_input("First Aircraft Callsign")
callsign_b=st.text_input("Second Aircraft Callsign")

if st.button("Calculate"):
  import requests
  data=requests.get("https://opensky-network.org/api/states/all?lamin=45&lamax=49&lomin=-124&lomax=-117").json()
  plane_a = None
  for state in data['states']:
    if state[1].strip().upper() == callsign_a:
        plane_a = state
        break  # found it, stop looping
      lat_a = plane_a[6]
    lon_a = plane_a[5]
