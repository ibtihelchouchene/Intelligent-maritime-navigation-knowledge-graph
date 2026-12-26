import pandas as pd
import streamlit as st

from ui import data
from ui.state import run
from ui.theme import chip, kpi_row, page_header

page_header("Vessel Database", "Technical profile of each ship, straight from the graph")
GROUPS = {
    "Identification": ["ship_id", "name", "ship_type", "data_origin"],
    "Navigation and propulsion": ["navigation_mode", "fuel_type", "draft", "max_speed", "cruising_speed",
                                  "fuel_capacity", "fuel_consumption_rate", "emission_factor"],
    "Passengers and hull": ["passenger_capacity", "passenger_comfort_rating", "hull_strength"],
}
UNITS = {"max_speed": " kn", "cruising_speed": " kn"}


def main(d):
    ships = data.ships(d)
    if not ships:
        st.info("No ships found in the graph.")
        return
    ship = st.selectbox("Select a vessel", ships, format_func=lambda s: s["name"])
    kpi_row([(k.replace("_", " ").capitalize(), f"{ship[k]}{UNITS.get(k, '')}", "", "ok")
             for k in ("draft", "max_speed", "cruising_speed", "fuel_capacity", "passenger_capacity") if k in ship])
    placed = {k for keys in GROUPS.values() for k in keys}
    groups = {**GROUPS, "Other attributes": [k for k in ship if k not in placed]}
    cols = st.columns(len(groups))
    for col, (title, keys) in zip(cols, groups.items()):
        rows = [(k.replace("_", " ").capitalize(), f"{ship[k]}{UNITS.get(k, '')}") for k in keys if k in ship]
        if rows:  # only fields that exist in the database are shown
            with col, st.container(border=True):
                st.subheader(title)
                st.dataframe(pd.DataFrame(rows, columns=["Field", "Value"]), hide_index=True, width="stretch")
    st.caption("Minimum speed is not stored in the graph. The MILP optimizer applies its own 10 kn floor.")
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.subheader("Equipment")
        eq = pd.DataFrame(data.ship_equipment(d, ship["ship_id"]))
        if eq.empty:
            st.caption("No equipment recorded.")
        else:
            eq["mitigates"] = eq["mitigates"].map(", ".join)
            st.dataframe(eq, hide_index=True, width="stretch")
    with right, st.container(border=True):
        st.subheader("Port compatibility (draft)")
        for p in data.ports(d):
            ok = p.get("max_draft") is not None and ship.get("draft") is not None and p["max_draft"] >= ship["draft"]
            st.markdown(f"{chip('Compatible' if ok else 'Too shallow', 'ok' if ok else 'crit')} {p['name']} "
                        f"(max draft {p.get('max_draft')})", unsafe_allow_html=True)


run(main)
