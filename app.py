# app.py: entry point of LSDatasheet. Run it with: streamlit run app.py
# Streamlit runs this file again from the top on every click, so it only puts
# the pieces together; all the work is in frontend/ (interface) and backend/ (RAG).

import streamlit as st

from frontend.styles import apply_styles
from frontend.state import init_state
from frontend.sidebar import render_sidebar
from frontend.chat import render_chat

# Wide layout so the chat has room; the icon is our logo
st.set_page_config(page_title="LSDatasheet", page_icon="assets/rag-icon.png", layout="wide")

apply_styles()
init_state()
render_sidebar()
render_chat()