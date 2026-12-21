import streamlit as st
import math

callsign_a=st.text_input("First Aircraft Callsign")
callsign_b=st.text_input("Second Aircraft Callsign")

if st.calculate:
  import requests
  data=requests.get(https://opensky-network.org/api/states/all?lamin=45&lamax=49&lomin=-124&lomax=-117).json
  if opensky[callsign]== callsign_a:
    lat_a=opensky[callsign][latitude]
