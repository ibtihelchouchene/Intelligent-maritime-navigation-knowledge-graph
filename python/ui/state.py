"""Database access for pages: one cached driver, one connection attempt per run."""
import streamlit as st

from kg.connection import GraphError, open_driver


@st.cache_resource(show_spinner="Connecting to the knowledge graph...")
def _driver():
    return open_driver()


def connect() -> None:
    """Called once per run by app.py. Failures are not cached, so a rerun retries."""
    try:
        st.session_state["db"] = (_driver(), None)
    except GraphError as exc:
        st.session_state["db"] = (None, str(exc))


def require_driver():
    driver, error = st.session_state.get("db", (None, "Start the dashboard with: streamlit run python/app.py"))
    if driver is None:
        st.error(f"Knowledge graph unavailable. {error}")
        st.button("Retry connection")  # any click reruns the script, which reconnects
        st.stop()
    return driver


def run(page_fn) -> None:
    """Run a page body with the driver; database problems become a readable error."""
    try:
        page_fn(require_driver())
    except GraphError as exc:
        st.error(str(exc))