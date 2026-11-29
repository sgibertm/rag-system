# chat.py: the main part of the app, on the right of the sidebar.
# - Header: logo, title and subtitle
# - Empty state: three steps that explain the app before a PDF is uploaded
# - Welcome summary: the first message after a PDF is uploaded (backend/summarizer.py)
# - Messages: the chat history in bubbles, like a messaging app (assignment, section 3.1)
# - Sources: the pages of every answer (buttons that open the page in the viewer)
#   and the chunks used, in an expandable section
# - Questions: sends the question to the backend and writes the answer token by token
# With a PDF loaded the page has two columns: the chat on the left and the PDF viewer
# (viewer.py) on the right.

import base64
import html
from pathlib import Path

import streamlit as st

from backend.api import LLMError, answer, finish_answer, summarize
from frontend.state import add_message
from frontend.viewer import go_to_page, is_busy, render_viewer


LOGO_PATH = Path(__file__).parent.parent / "assets" / "rag-logo.png"   # blue logo
USER_AVATAR = ":material/person:"
ASSISTANT_AVATAR = "assets/rag-icon.png"
CHAT_HEIGHT = 640   # px of the box with the messages (it scrolls), the question box goes below


# Header
@st.cache_data
def logo_base64():
    # Read only once: the logo goes inside HTML, so it has to be base64 text
    return base64.b64encode(LOGO_PATH.read_bytes()).decode()


def render_header():
    st.markdown(f"""
        <div class="lsd-header">
            <img class="lsd-header-logo" src="data:image/png;base64,{logo_base64()}">
            <div>
                <div class="lsd-title">LSDatasheet</div>
                <div class="lsd-subtitle">Chat with your datasheets: answers with page references.</div>
            </div>
        </div>
    """, unsafe_allow_html=True)


# Empty State (before any PDF is uploaded)
def render_empty_state():
    st.markdown("""
        <div class="lsd-empty">
            <h3>Start by uploading a datasheet</h3>
            Upload a PDF in the sidebar and ask anything about it.
            <div class="lsd-steps">
                <div class="lsd-step">
                    <div class="lsd-step-number">1</div>
                    <div class="lsd-step-title">Upload</div>
                    <div class="lsd-step-text">A datasheet, manual or exam in PDF.</div>
                </div>
                <div class="lsd-step">
                    <div class="lsd-step-number">2</div>
                    <div class="lsd-step-title">Read</div>
                    <div class="lsd-step-text">It is split, embedded and summarized.</div>
                </div>
                <div class="lsd-step">
                    <div class="lsd-step-number">3</div>
                    <div class="lsd-step-title">Ask</div>
                    <div class="lsd-step-text">Get answers with the pages they come from.</div>
                </div>
            </div>
        </div>
    """, unsafe_allow_html=True)


# Sources
def open_source_page(key):
    # Called when a page button is clicked: shows that page in the viewer
    page = st.session_state[key]
    if page is not None:   # None if the selected button is clicked again
        go_to_page(page)


def render_sources(sources, index):
    # Page buttons (each page once, sorted) and the text of every chunk used.
    # index = position of the message in the history, so every answer has its own buttons
    pages = []
    for source in sources:
        if source["page"] not in pages:
            pages.append(source["page"])
    pages.sort()

    key = f"sources_{index}"
    st.pills("Sources", pages, format_func=lambda page: f"p. {page}", key=key,
             on_change=open_source_page, args=(key,), disabled=is_busy())

    with st.expander(f"See the text used ({len(sources)} passages)"):
        for source in sources:
            text = html.escape(source["text"])
            # One line: the chunk box keeps line breaks (pre-wrap), so no extra spaces here
            chunk_html = f'<div class="lsd-chunk"><div class="lsd-chunk-page">PAGE {source["page"]}</div>{text}</div>'
            st.markdown(chunk_html, unsafe_allow_html=True)


# Messages
def render_message(message, index):
    # One bubble: blue on the right for the user, white on the left for the assistant
    if message["role"] == "user":
        with st.chat_message("user", avatar=USER_AVATAR):
            # The hidden marker makes the CSS paint this bubble as the user's
            text = html.escape(message["content"])
            st.markdown(f'<span class="lsd-user"></span>{text}', unsafe_allow_html=True)
        return

    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        if message["abstained"]:
            st.markdown(f'<span class="lsd-abstain"></span>{message["content"]}', unsafe_allow_html=True)
        else:
            st.markdown(message["content"])
            if message["sources"]:
                render_sources(message["sources"], index)


# Welcome Summary
def write_welcome():
    # Summary of the whole document, written once when the PDF is loaded.
    # need_summary only changes to False at the end: if the run is stopped halfway
    # (any click makes Streamlit start again), the summary is started again too
    settings = st.session_state.settings

    language = settings["language"]
    if language == "Auto":
        language = "English"

    with st.spinner("Reading the whole document to summarize it..."):
        try:
            welcome = summarize(st.session_state.doc["doc_id"], language)
        except LLMError as error:
            st.session_state.need_summary = False   # do not try again in a loop
            st.error(str(error))
            return
    st.session_state.need_summary = False
    add_message("assistant", welcome)
    st.rerun()   # draw the page again, so the viewer arrows work again


# Questions
def answer_question(question):
    # Shows the question, streams the answer and saves both in the history
    history = list(st.session_state.messages)   # previous messages, without this question
    add_message("user", question)
    render_message(st.session_state.messages[-1], len(st.session_state.messages) - 1)

    with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
        try:
            with st.spinner("Searching the document..."):
                sources, stream = answer(question, history, st.session_state.doc["doc_id"],
                                         st.session_state.settings)
            full_text = st.write_stream(stream)
        except LLMError as error:
            st.error(str(error))
            return

    text, abstained = finish_answer(full_text)
    if abstained:
        sources = None
    else:
        go_to_page(sources[0]["page"])   # the viewer opens the page of the best chunk
    add_message("assistant", text, sources, abstained)
    st.rerun()   # draw it again from the history, with its sources and colours


# Chat Page
def render_chat():
    # Without a PDF: the empty state. With a PDF: chat on the left and PDF viewer on the right
    render_header()

    if st.session_state.doc is None:
        render_empty_state()
        st.chat_input("Upload a PDF to start", disabled=True)
        return

    chat_column, viewer_column = st.columns([3, 2], gap="large")

    # The viewer is drawn first: answer_question() calls st.rerun() at the end,
    # and anything drawn after it would not appear while the answer is being written
    with viewer_column:
        render_viewer()

    with chat_column:
        messages_box = st.container(height=CHAT_HEIGHT, border=False)
        with messages_box:
            if st.session_state.need_summary:
                write_welcome()
            for index, message in enumerate(st.session_state.messages):
                render_message(message, index)

        question = st.chat_input("Ask something about the document...", key="question")
        if question:
            with messages_box:
                answer_question(question)