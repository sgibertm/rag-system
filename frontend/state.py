# state.py: what the app remembers between reruns.
# Streamlit runs app.py again on every click, so normal variables are lost.
# Everything that has to survive (the chat, the loaded PDF, the settings...)
# is kept in st.session_state, and this file creates it and changes it.

import copy
import streamlit as st

# Session State Keys
DEFAULTS = {
    "messages": [],         # chat history: {"role", "content", "sources", "abstained"}
    "doc": None,            # loaded PDF: {"doc_id", "name", "n_pages", "n_chunks"}
    "doc_key": None,        # name + size of the uploaded file, to detect a new upload
    "need_summary": False,  # True right after a PDF is loaded: write the welcome message
    "settings": {},         # filled by the sidebar on every run
    "pdf_bytes": None,      # original file of the loaded PDF
    "viewer_page": 1,       # page shown when the PDF pages are displayed
}


# Initialization
def init_state():
    # Creates the keys that don't exist yet (only on the first run)
    for key, value in DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = copy.deepcopy(value)   # a new list/dict, not the one in DEFAULTS


# Helpers
def reset_conversation():
    # Empty chat; if a PDF is loaded, the welcome message is written again
    st.session_state.messages = []
    if st.session_state.doc is not None:
        st.session_state.need_summary = True


def add_message(role, content, sources=None, abstained=False):
    # role = "user" or "assistant"; sources = chunks used for the answer (only assistant)
    st.session_state.messages.append({
        "role": role,
        "content": content,
        "sources": sources,
        "abstained": abstained,
    })