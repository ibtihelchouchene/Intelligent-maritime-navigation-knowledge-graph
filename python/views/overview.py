from html import escape

import pandas as pd
import streamlit as st

from ui import data
from ui.charts import CAPTION, network_figure
from ui.state import run
from ui.theme import chip, kpi_row, page_header, poster

page_header("Grand Line Command Center", "Fleet, ports, routes and navigation alerts at a glance")
TONE = {"critical": "crit", "high": "warn"}


def main(d):
    c = data.counts(d)
    kpi_row([
        ("Ships", c["ships"], "in the fleet registry", "ok"),
        ("Ports", c["ports"], "", "ok"),
        ("Route legs", c["legs"], f"{c['routes']} stored voyages"),
        ("Regulations", c["regulations"], "hard and soft rules"),
        ("Weather alerts", c["hazard_alerts"], f"across {c['weather_zones']} zones", "crit"),
        ("Optimized voyages", c["optimized_voyages"], "written back to the graph", "ok"),
    ])
    zones = data.zones(d)
    left, right = st.columns([2, 1])
    with left, st.container(border=True):
        st.subheader("Maritime network")
        st.plotly_chart(network_figure(data.ports(d), data.legs(d), zones), width="stretch", theme=None)
        st.caption(CAPTION)
    with right, st.container(border=True):
        st.subheader("Navigation alerts")
        lines = [f"{chip(str(h['severity']), TONE.get(str(h['severity']).lower(), 'ok'))} "
                 f"<b>{escape(z['name'])}</b>: {escape(str(h['hazard']))}" for z in zones for h in z["hazards"]]
        lines += [f"{chip('Info')} <b>{escape(z['name'])}</b>: no hazard recorded" for z in zones if not z["hazards"]]
        st.markdown("<br>".join(lines) or "No alerts.", unsafe_allow_html=True)
        st.caption("Severity comes from the graph's hazard links. These are benchmark values, not live observations.")
    left, right = st.columns([2, 1])
    with left, st.container(border=True):
        st.subheader("Recent optimization results")
        rows = data.results(d)
        if rows:
            df = pd.DataFrame(rows)
            df["legs"] = df["legs"].map(len)
            show = [k for k in ("name", "target_ship_id", "total_distance", "estimated_duration_hours", "legs") if k in df]
            st.dataframe(df[show], hide_index=True, width="stretch")
            st.caption("Stored voyages carry no timestamp, so they are listed by name.")
        else:
            st.info("No optimized voyages stored yet. Run the optimizer (Phase 6) or export_and_writeback.py.")
    with right, st.container(border=True):
        st.subheader("Current voyage")
        v = st.session_state.get("voyage")
        if v:
            poster(v["ship"], v["ports"], v["nm"], v["hours"])
        else:
            st.caption("Plan a voyage on the Maritime Map page and it appears here.")
        st.markdown(chip("Graph connected") + " " + chip("Benchmark data", "warn"), unsafe_allow_html=True)


run(main)
