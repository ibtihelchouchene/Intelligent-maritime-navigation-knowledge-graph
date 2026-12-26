import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from optimize_voyage import OBJECTIVES
from services import voyages as svc
from ui import data
from ui.state import run
from ui.theme import GOLD, PARCHMENT, RED, TURQUOISE, WHITE, kpi_row, page_header

page_header("Performance Analysis & Scenarios", "Baseline voyage against optimized alternatives")
COLORS = [GOLD, TURQUOISE, "#7BD389", "#6FA8DC", "#C792EA", WHITE, "#FF9F43", PARCHMENT, RED]
METRICS = [("hours", "Travel time (h)"), ("nm", "Distance (nm)"), ("fuel", "Fuel"), ("emissions", "CO2"),
           ("risk", "Safety risk (model)"), ("discomfort", "Discomfort (model)")]
AXES = [("hours", "Time"), ("nm", "Distance"), ("fuel", "Fuel and CO2"), ("risk", "Safety"), ("discomfort", "Comfort")]
EST = "Estimate at cruising speed"
OPT = "Model optimum (MILP)"


def from_route(label, r):
    return dict(label=label, basis=EST, hours=r["total_hours"], nm=r["total_nm"], fuel=r["total_fuel"],
                emissions=r["emissions"], discomfort=r["discomfort_idx"], risk=r["safety_risk"],
                berries=r["total_berries"], leg_ids=r["leg_ids"], plan=None)


def from_milp(label, r):
    return dict(label=label, basis=OPT, hours=r["total_hours"], nm=r["total_nm"], fuel=r["total_fuel"],
                emissions=r["emissions"], discomfort=r["discomfort"], risk=r["risk"], berries=r["berries"],
                leg_ids=r["leg_ids"], plan=r["leg_plan"])


def auto_scenarios(routes):
    picks = [("Baseline: fastest at cruising speed", routes[0])]
    for label, key in (("Shortest distance", "total_nm"), ("Lowest fuel", "total_fuel"),
                       ("Safest", "safety_risk"), ("Most comfortable", "discomfort_idx")):
        picks.append((label, min(routes, key=lambda r: r[key])))
    best, _ = svc.recommend(routes, {k: 1 / len(OBJECTIVES) for k in OBJECTIVES})
    if best:
        picks.append(("Balanced (equal weights)", best))
    merged = {}  # identical passages are shown once, under every name they earned
    for label, r in picks:
        merged.setdefault(tuple(r["leg_ids"]), ([], r))[0].append(label)
    return [from_route(" / ".join(labels), r) for labels, r in merged.values()]


def pct(v, ref):
    return f"{(v / ref - 1) * 100:+.1f}%" if ref else "n/a"


def main(d):
    ships, ports, legs = data.ships(d), data.ports(d), data.legs(d)
    if not ships or not ports:
        st.info("No ships or ports found in the graph.")
        return
    names, ids = {p["port_id"]: p["name"] for p in ports}, [p["port_id"] for p in ports]
    c1, c2, c3 = st.columns(3)
    ship = c1.selectbox("Vessel", ships, format_func=lambda s: s["name"])
    origin = c2.selectbox("Departure port", ids, index=ids.index("PORT_WATER7_01") if "PORT_WATER7_01" in ids else 0, format_func=names.get)
    rest = [i for i in ids if i != origin]
    dest = c3.selectbox("Destination port", rest, index=rest.index("PORT_FISHMAN_01") if "PORT_FISHMAN_01" in rest else 0, format_func=names.get)
    ship_ctx, net = data.engine(d, ship["ship_id"])
    routes, _ = svc.candidate_routes(ship_ctx, net, origin, dest)
    if not routes:
        st.warning(f"No feasible route for {ship['name']} from {names[origin]} to {names[dest]}.")
        return

    scenarios, key = auto_scenarios(routes), (ship["ship_id"], origin, dest)
    store = st.session_state.setdefault("analysis_milp", {})
    if st.button("Add MILP optimized scenarios (minimum time and minimum fuel)"):
        top = int(ship_ctx["max_speed"])
        speeds = [float(v) for v in range(min(10, top), top + 1)]
        with st.spinner("Solving two MILPs..."):
            try:
                store[key] = {m: svc.solve_milp(ship_ctx, net, origin, dest, speeds, True, m) for m in ("min_time", "min_fuel")}
            except Exception as exc:
                store[key] = {"error": f"Solver error: {exc}"}
    for mode, out in store.get(key, {}).items():
        if mode == "error":
            st.error(out)
        elif out[0] is None:
            st.warning(f"MILP {mode}: {out[1]}")
        else:
            scenarios.append(from_milp("MILP: " + ("minimum time" if mode == "min_time" else "minimum fuel"), out[0]))
    for i, r in enumerate(st.session_state.get("runs", [])):
        scenarios.append({**r, "label": f"Saved {i + 1}: {r['label']}", "basis": "Saved from the optimizer page",
                          "leg_ids": None, "plan": r.get("plan")})

    labels = [s["label"] for s in scenarios]
    chosen_labels = st.multiselect("Scenarios to compare (the first is the reference)", labels,
                                   default=[s["label"] for s in scenarios if not s["label"].startswith("Saved")])
    chosen = [s for s in scenarios if s["label"] in chosen_labels]
    if not chosen:
        st.info("Pick at least one scenario.")
        return
    ref = chosen[0]
    kpi_row([("Reference time", f"{ref['hours']:.1f} h", ref["label"][:38], "ok"), ("Distance", f"{ref['nm']:.0f} nm", ""),
             ("Fuel", ref["fuel"], ""), ("CO2", ref["emissions"], "fuel x emission factor"),
             ("Safety risk", ref["risk"], "model score"), ("Discomfort", ref["discomfort"], "model score")])
    color = {s["label"]: COLORS[i % len(COLORS)] for i, s in enumerate(chosen)}
    t_table, t_bars, t_radar, t_fuel, t_speed = st.tabs(["Table", "Comparison charts", "Radar", "Fuel and CO2", "Speed profile"])

    with t_table:
        rows = [{"Scenario": s["label"], "Basis": s["basis"], "Time (h)": s["hours"], "Distance (nm)": s["nm"],
                 "Fuel": s["fuel"], "CO2": s["emissions"], "Risk": s["risk"], "Discomfort": s["discomfort"],
                 "Cost (berries)": s["berries"], "Time vs ref": pct(s["hours"], ref["hours"]),
                 "Fuel vs ref": pct(s["fuel"], ref["fuel"]),
                 "Single tank": "Yes" if s["fuel"] <= ship_ctx["fuel_capacity"] else "No, needs bunkering"} for s in chosen]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption("Every value is a model output on benchmark data, not a measurement. Cruising-speed rows are estimates. "
                   "MILP rows are model optima that assume 2 h refuel stops and 2.5 berries per fuel unit.")

    with t_bars:
        fig = make_subplots(rows=2, cols=3, subplot_titles=[m[1] for m in METRICS])
        for s in chosen:
            for j, (k, title) in enumerate(METRICS):
                fig.add_trace(go.Bar(name=s["label"], x=[title], y=[s[k]], marker_color=color[s["label"]],
                                     legendgroup=s["label"], showlegend=j == 0), row=j // 3 + 1, col=j % 3 + 1)
        fig.update_xaxes(showticklabels=False)
        fig.update_layout(barmode="group", height=540, legend=dict(orientation="h", y=-0.08))
        st.plotly_chart(fig, width="stretch", theme=None)

    with t_radar:
        fig = go.Figure()
        for s in chosen:
            r = []
            for k, _ in AXES:
                vals = [x[k] for x in chosen]
                r.append(1.0 if max(vals) == min(vals) else 1 - (s[k] - min(vals)) / (max(vals) - min(vals)))
            theta = [a[1] for a in AXES]
            fig.add_trace(go.Scatterpolar(r=r + r[:1], theta=theta + theta[:1], fill="toself", opacity=0.55,
                                          name=s["label"], line=dict(color=color[s["label"]])))
        fig.update_layout(height=500, polar=dict(bgcolor="rgba(0,0,0,0)", radialaxis=dict(range=[0, 1], showticklabels=False)))
        st.plotly_chart(fig, width="stretch", theme=None)
        st.caption("Relative scores: 1 is the best of the scenarios shown on that axis, 0 the worst. Distance is shown but is not "
                   "one of the engine's five objectives. Comfort is the inverse of the discomfort index.")

    with t_fuel:
        fig = go.Figure(go.Bar(y=[s["label"] for s in chosen], x=[s["fuel"] for s in chosen], orientation="h",
                               marker_color=[color[s["label"]] for s in chosen], customdata=[s["emissions"] for s in chosen],
                               hovertemplate="%{y}<br>Fuel %{x}<br>CO2 %{customdata}<extra></extra>"))
        fig.add_vline(x=ship_ctx["fuel_capacity"], line_dash="dash", line_color=GOLD, annotation_text="Tank capacity")
        fig.update_layout(height=120 + 60 * len(chosen), xaxis_title="Fuel (units as stored in the graph)")
        st.plotly_chart(fig, width="stretch", theme=None)
        st.caption("CO2 is fuel times the vessel's emission factor, so it follows fuel exactly. Bars past the dashed line need refuelling.")

    with t_speed:
        by_id, by_name = {l["leg_id"]: l["distance"] for l in legs}, {l["name"]: l["distance"] for l in legs}
        fig = go.Figure()
        for s in chosen:
            if s["plan"]:
                segs = [(by_name.get(n), spd) for n, spd in s["plan"]]
            elif s["leg_ids"]:
                segs = [(by_id.get(i), ship_ctx["cruising_speed"]) for i in s["leg_ids"]]
            else:
                continue
            xs, ys, cum = [], [], 0.0
            for dist, spd in segs:
                if dist is not None:
                    xs += [cum, cum + dist]
                    ys += [spd, spd]
                    cum += dist
            fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=s["label"], line=dict(color=color[s["label"]], width=3)))
        fig.update_layout(height=420, xaxis_title="Distance along the voyage (nm)", yaxis_title="Speed (kn)")
        st.plotly_chart(fig, width="stretch", theme=None)
        st.caption("Cruising-speed scenarios sail every leg at the vessel's cruising speed. MILP scenarios use the optimizer's "
                   "speed for each leg. Saved scenarios without a leg plan are not drawn.")


run(main)
