from html import escape

import pandas as pd
import streamlit as st

from kg import graph_view
from optimize_voyage import OBJECTIVES
from services import voyages as svc
from ui import data
from ui.dual_map import dual_map
from ui.state import run
from ui.theme import GOLD, TURQUOISE, WHITE, chip, kpi_row, page_header

page_header("Maritime Map", "One Piece world map and Neo4j knowledge graph, synchronised")
TONE = {"critical": "crit", "high": "warn"}
KINDS = ["Ship", "Port", "Route", "Leg", "Regulation", "WeatherZone"]
CRITERIA = [("Shortest distance", "total_nm", GOLD), ("Fastest", "total_hours", TURQUOISE),
            ("Lowest fuel and CO2", "total_fuel", "#7BD389"), ("Safest", "safety_risk", "#6FA8DC"),
            ("Most comfortable", "discomfort_idx", "#C792EA")]


@st.cache_data(ttl=300, show_spinner="Reading the knowledge graph...")
def graph(_d):
    return graph_view.graph_elements(_d)


@st.cache_data(ttl=30)
def details(_d, entity_id):
    return graph_view.entity_details(_d, entity_id)


def pick_default(ids, wanted):
    return ids.index(wanted) if wanted in ids else 0


def build_passages(routes):
    out = [dict(label=label, color=color, route=(r := min(routes, key=lambda x: x[key])),
                name=f"{label}: {r['total_nm']:.0f} nm, {r['total_hours']:.0f} h") for label, key, color in CRITERIA]
    best, _ = svc.recommend(routes, {k: 1 / len(OBJECTIVES) for k in OBJECTIVES})
    if best:
        out.append(dict(label="Balanced (equal weights)", color=WHITE, route=best,
                        name=f"Balanced: {best['total_nm']:.0f} nm, {best['total_hours']:.0f} h"))
    return out


def main(d):
    ships, ports, legs, zones = data.ships(d), data.ports(d), data.legs(d), data.zones(d)
    if not ships or not ports:
        st.info("No ships or ports found in the graph.")
        return
    names, ids = {p["port_id"]: p["name"] for p in ports}, [p["port_id"] for p in ports]
    c1, c2, c3, c4 = st.columns(4)
    ship = c1.selectbox("Vessel", ships, format_func=lambda s: s["name"])
    origin = c2.selectbox("Departure port", ids, index=pick_default(ids, "PORT_WATER7_01"), format_func=names.get)
    rest = [i for i in ids if i != origin]
    dest = c3.selectbox("Destination port", rest, index=pick_default(rest, "PORT_FISHMAN_01"), format_func=names.get)
    via = c4.selectbox("Intermediate stop", [None] + [i for i in rest if i != dest],
                       format_func=lambda i: "No required stop" if i is None else names[i])
    ship_ctx, net = data.engine(d, ship["ship_id"])
    routes, log = svc.candidate_routes(ship_ctx, net, origin, dest, via)
    passages = build_passages(routes) if routes else []
    if not routes:
        st.warning(f"{ship['name']} has no feasible route from {names[origin]} to {names[dest]}"
                   + (f" calling at {names[via]}." if via else "."))
        with st.expander("Legs this vessel cannot use"):
            st.write(log or "None recorded.")
    saved = st.session_state.get("milp")  # a MILP run for this same voyage on the Voyage Optimizer page
    extra = []
    if saved and saved["params"][:3] == (ship["ship_id"], origin, dest) and saved["out"][0]:
        r, sim = saved["out"][0], not saved["params"][-1]
        label = "MILP optimized" + (" (simulated: bans off)" if sim else "")
        extra = [dict(label=label, color="#FF9F43", route=None, name=f"{label}: {r['total_nm']:.0f} nm, {r['total_hours']:.0f} h",
                      leg_ids=r["leg_ids"])]
    allp = [{**p, "leg_ids": p["route"]["leg_ids"] if p["route"] else p["leg_ids"]} for p in passages] + extra

    s1, s2, s3 = st.columns([2, 3, 1])
    search = s1.text_input("Search the map and graph", placeholder="e.g. Water 7, Calm Belt, Sunny")
    kinds = s2.multiselect("Entity filter", KINDS, default=KINDS)
    height = s3.slider("Panel height", 520, 1000, 720, 20)
    p1, p2 = st.columns(2)
    shown = p1.multiselect("Passages on the map", [p["label"] for p in allp], default=[p["label"] for p in allp])
    visible = [p for p in allp if p["label"] in shown]
    inspectable = [p for p in visible if p["route"]]
    sel_label = p2.selectbox("Focus a passage in both views", ["None"] + [p["label"] for p in inspectable])
    focus = next((p for p in inspectable if p["label"] == sel_label), None)

    nodes, edges = graph(d)
    sel = dual_map(ports, legs, zones, nodes, edges,
                   [dict(name=p["name"], color=p["color"], leg_ids=p["leg_ids"]) for p in visible], kinds, search,
                   focus["leg_ids"] if focus else [], focus["label"] if focus else "", height)
    st.caption("Click a port, leg, passage or graph node: both views highlight it. Scroll to zoom, drag to pan. "
               "Weather zones and regulations have no map position, so selecting them highlights their related ports and legs.")

    if sel and sel.get("kind") != "Passage":
        info = details(d, sel["id"])
        if info:
            with st.container(border=True):
                st.subheader(f"{info['kind']}: {info.get('name', sel['id'])}")
                left, right = st.columns(2)
                props = [(k, str(v)) for k, v in info.items() if k not in ("kind", "relations")]
                left.dataframe(pd.DataFrame(props, columns=["Field", "Value"]), hide_index=True, width="stretch")
                right.dataframe(pd.DataFrame(info["relations"]), hide_index=True, width="stretch")
                st.caption("Read from Neo4j for the selected entity (cached for 30 seconds).")
    elif sel:
        st.caption(f"Passage selected on the map: {sel['id']}")

    if not inspectable:
        return
    st.dataframe(pd.DataFrame([{"Passage": p["label"], "Route": p["route"]["ports"], "Distance (nm)": p["route"]["total_nm"],
                                "Time (h)": p["route"]["total_hours"], "Fuel": p["route"]["total_fuel"],
                                "Risk": p["route"]["safety_risk"]} for p in inspectable]), hide_index=True, width="stretch")
    st.caption("Times and fuel are estimated at cruising speed, and risk is a model score. The MILP passage comes from the Voyage Optimizer page.")
    sel_route = (focus or inspectable[0])["route"]
    st.session_state["voyage"] = {"ship": ship["name"], "ports": sel_route["ports"], "nm": sel_route["total_nm"],
                                  "hours": sel_route["total_hours"]}
    kpi_row([("Total distance", f"{sel_route['total_nm']:.0f} nm", "from the legs", "ok"),
             ("Travel time", f"{sel_route['total_hours']:.1f} h", "estimated at cruising speed, incl. port time"),
             ("Fuel check", sel_route["fuel_ok"], "one tank, no refuelling" if sel_route["fuel_ok"] == "OK" else "needs bunkering",
              "ok" if sel_route["fuel_ok"] == "OK" else "crit"),
             ("Safety risk index", sel_route["safety_risk"], "model score, simulated")])
    left, right = st.columns(2)
    with left, st.container(border=True):
        st.subheader("Potential hazards")
        used = set(sel_route["leg_ids"])
        found = [f"{chip(str(h['severity']), TONE.get(str(h['severity']).lower(), 'ok'))} <b>{escape(z['name'])}</b>: "
                 f"{escape(str(h['hazard']))}" for z in zones if used & {x["leg_id"] for x in z["legs"]} for h in z["hazards"]]
        st.markdown("<br>".join(found) or "No hazards recorded on this route.", unsafe_allow_html=True)
    with right, st.container(border=True):
        st.subheader("Navigation constraints")
        st.markdown(f"Route: {escape(sel_route['corridor'])}<br>Notes: {escape(sel_route['notes'])}", unsafe_allow_html=True)
        st.markdown(f"Draft-compatible ports: {escape(', '.join(names[i] for i in ids if net['ports'][i]['max_draft'] >= ship_ctx['draft']))}")


run(main)
