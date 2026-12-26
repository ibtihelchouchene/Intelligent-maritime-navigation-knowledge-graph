"""Grand Line Navigation Command Center. Run from the project root: streamlit run python/app.py"""
import streamlit as st

st.set_page_config(page_title="Grand Line | Navigation Command", page_icon="🧭", layout="wide")

from ui.state import connect  # noqa: E402
from ui.theme import apply_theme, chip  # noqa: E402

apply_theme()
connect()

pages = [
    st.Page("views/overview.py", title="Command Center", icon=":material/explore:", default=True),
    st.Page("views/ships.py", title="Vessels", icon=":material/directions_boat:"),
    st.Page("views/navigation_map.py", title="Navigation Map", icon=":material/map:"),
    st.Page("views/weather.py", title="Weather & Regulations", icon=":material/thunderstorm:"),
    st.Page("views/optimizer.py", title="Voyage Optimizer", icon=":material/tune:"),
    st.Page("views/analysis.py", title="Scenario Analysis", icon=":material/analytics:"),
]
page = st.navigation(pages)

driver, _ = st.session_state["db"]
with st.sidebar:
    st.markdown(chip("Knowledge graph connected", "ok") if driver else chip("Knowledge graph offline", "crit"),
                unsafe_allow_html=True)
    st.caption("Benchmark data is synthetic. Simulated and estimated values are labelled as such.")

page.run()
