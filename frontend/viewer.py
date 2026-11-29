# viewer.py: shows the pages of the loaded PDF next to the chat.
# The student can read the page an answer comes from without leaving the app:
# - the viewer jumps to the first page used in every new answer
# - the page buttons under each answer (chat.py) open that page
# - the arrows move to the previous or next page
# Each page is drawn as an image with PyMuPDF (the same library that reads the text).

import pymupdf
import streamlit as st

ZOOM = 1.6   # 1.0 = 72 dpi; 1.6 is sharp enough without making the image too heavy


# Page Image
@st.cache_data(show_spinner=False, max_entries=64)
def render_page(_pdf_bytes, doc_key, page_number):
    # Returns one page of the PDF as a PNG image.
    with pymupdf.open(stream=_pdf_bytes, filetype="pdf") as pdf:
        page = pdf[page_number - 1]   # our pages start at 1, PyMuPDF at 0
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM))
        return pixmap.tobytes("png")


@st.cache_data(show_spinner=False)
def count_pages(_pdf_bytes, doc_key):
    # All the pages of the PDF (doc["n_pages"] only counts the pages with text)
    with pymupdf.open(stream=_pdf_bytes, filetype="pdf") as pdf:
        return pdf.page_count


# Navigation
def is_busy():
    # True while the welcome summary or an answer is being written.
    # Any click makes Streamlit start the script again and would cut the text in the middle,
    # so the page buttons are turned off until it is finished.
    # "question" is the key of the chat input (chat.py): it has the text only in the run that answers it
    return st.session_state.need_summary or bool(st.session_state.get("question"))


def last_page():
    return count_pages(st.session_state.pdf_bytes, st.session_state.doc_key)


def go_to_page(page_number):
    # Changes the page shown, always between 1 and the last page
    st.session_state.viewer_page = max(1, min(page_number, last_page()))


def render_controls():
    page = st.session_state.viewer_page
    total = last_page()
    busy = is_busy()

    previous, counter, following = st.columns([1, 3, 1], vertical_alignment="center")
    previous.button("◀", key="viewer_previous", use_container_width=True,
                    disabled=busy or page <= 1, on_click=go_to_page, args=(page - 1,))
    counter.markdown(f'<div class="lsd-viewer-counter">Page {page} of {total}</div>',
                     unsafe_allow_html=True)
    following.button("▶", key="viewer_next", use_container_width=True,
                     disabled=busy or page >= total, on_click=go_to_page, args=(page + 1,))


# Viewer
def render_viewer():
    if st.session_state.pdf_bytes is None:
        return

    render_controls()
    image = render_page(st.session_state.pdf_bytes, st.session_state.doc_key,
                        st.session_state.viewer_page)
    st.image(image, use_container_width=True)