import pandas as pd
import streamlit as st

from optimize_voyage import OBJECTIVES, STAKEHOLDER_PROFILES, recommend_by_stakeholder
from services import voyages as svc
from ui import data
from ui.charts import network_figure
from ui.state import run
from ui.theme import kpi_row, page_header

page_header("Voyage Optimization Engine", "Your existing engines, configured and run from here")
LABELS = {"total_hours": "Travel time", "total_fuel": "Fuel (CO2 follows fuel)", "discomfort_idx": "Discomfort",
          "safety_risk": "Safety risk", "total_berries": "Cost (berries)"}
COLS = {"pareto_status": "Pareto", "total_nm": "Distance (nm)", "total_hours": "Time (h)", "total_fuel": "Fuel",
        "emissions": "CO2", "discomfort_idx": "Discomfort", "safety_risk": "Risk", "total_berries": "Cost (berries)",
        "fuel_ok": "Fuel check", "ports": "Route"}
ROUTE_KEYS = dict(hours="total_hours", nm="total_nm", fuel="total_fuel", emissions="emissions",
                  discomfort="discomfort_idx", risk="safety_risk", berries="total_berries")
MILP_KEYS = dict(hours="total_hours", nm="total_nm", fuel="total_fuel", emissions="emissions",
                 discomfort="discomfort", risk="risk", berries="berries")


def save_run(label, engine, result, keys, **extra):
    st.session_state.setdefault("runs", []).append(
        {"label": label, "engine": engine, **{k: result[v] for k, v in keys.items()}, **extra})


def main(d):
    ships, ports, legs, zones = data.ships(d), data.ports(d), data.legs(d), data.zones(d)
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
    conditional = [r["regulation_id"] for r in data.regulations(d) if r.get("effective_condition")]
    active = st.toggle("Apply conditional regulations (e.g. the Buster Call ban)", value=True, disabled=not conditional)
    if not active:
        net = svc.relax_conditional(net, conditional)
        st.warning("SIMULATED scenario: conditional bans are off for this run only. The graph is unchanged.")
    routes, _ = svc.candidate_routes(ship_ctx, net, origin, dest)
    roles = {origin: "Departure", dest: "Arrival"}
    t1, t2 = st.tabs(["Route comparison (5 objectives)", "Speed and refuelling plan (MILP)"])

    with t1:
        if not routes:
            st.warning(f"No feasible route for {ship['name']} from {names[origin]} to {names[dest]}.")
        else:
            df = pd.DataFrame(routes)[list(COLS)].rename(columns=COLS)
            df.index += 1
            st.dataframe(df, width="stretch")
            st.caption("Evaluated at cruising speed. Distance is reported but is not one of the engine's five objectives.")
            pareto = [r for r in routes if r["pareto_status"] == "PARETO-OPTIMAL"]
            for profile, corridor, score in recommend_by_stakeholder(pareto):
                st.markdown(f"**{profile}** (engine profile): {corridor} (score {score})")
            profile = st.selectbox("Set the weights from a stakeholder profile", [*STAKEHOLDER_PROFILES, "Custom"])
            raw = {k: col.slider(LABELS[k], 0, 100, round(STAKEHOLDER_PROFILES.get(profile, {}).get(k, 0.2) * 100),
                                 key=f"w_{profile}_{k}") for col, k in zip(st.columns(5), OBJECTIVES)}
            if not sum(raw.values()):
                st.warning("Give at least one objective a weight above zero.")
            else:
                best, score = svc.recommend(routes, {k: v / sum(raw.values()) for k, v in raw.items()})
                st.success(f"Recommended with your weights: {best['ports']} ({best['corridor']}), score {score}. Lower is better.")
                st.plotly_chart(network_figure(ports, legs, zones, set(best["leg_ids"]), roles, height=380), width="stretch", theme=None, key="opt_weighted_map")
                if st.button("Save as a scenario for comparison"):
                    save_run(f"Weighted pick: {best['ports']}", "Route comparison", best, ROUTE_KEYS)
                    st.toast("Saved. Compare it on the Scenario Analysis page.")

    with t2:
        mode = st.radio("Objective", ["min_time", "min_fuel"], horizontal=True,
                        format_func={"min_time": "Minimize travel time", "min_fuel": "Minimize fuel and CO2"}.get)
        a, b, c = st.columns(3)
        top = int(ship_ctx["max_speed"])
        lo, hi = a.slider("Speed range (kn)", 5, top, (min(10, top), top))
        step = b.number_input("Speed step (kn)", 1, 5, 1)
        refuel = b.checkbox("Allow refuelling at ports", True)
        deadline = c.number_input("Deadline (h), 0 = none", 0.0, 3000.0, 0.0, 10.0)
        st.caption("Refuel time (2 h) and fuel price (2.5 berries per unit) are fixed assumptions in optimize_milp.py, not graph data.")
        params = (ship["ship_id"], origin, dest, mode, lo, hi, step, refuel, deadline, active)
        if st.button("Run MILP optimization", type="primary"):
            with st.spinner("Solving the MILP..."):
                try:
                    out = svc.solve_milp(ship_ctx, net, origin, dest, [float(v) for v in range(lo, hi + 1, int(step))],
                                         refuel, mode, deadline or None)
                except Exception as exc:  # solver backend problems should not crash the page
                    out = (None, f"Solver error: {exc}")
            st.session_state["milp"] = {"params": params, "out": out}
        saved = st.session_state.get("milp")
        if saved and saved["params"] == params:
            r, why = saved["out"]
            if r is None:
                st.error(why)
            else:
                kpi_row([("Travel time", f"{r['total_hours']:.1f} h", f"{r['sail_hours']:.1f} h sailing", "ok"),
                         ("Distance", f"{r['total_nm']:.0f} nm", "from the legs"), ("Fuel", r["total_fuel"], f"refuel: {r['refuels']}"),
                         ("CO2", r["emissions"], "fuel x emission factor"), ("Safety risk", r["risk"], "model score"),
                         ("Discomfort", r["discomfort"], "model score")])
                st.dataframe(pd.DataFrame(r["leg_plan"], columns=["Leg", "Speed (kn)"]), hide_index=True, width="stretch")
                st.markdown(f"Port services: {r['services']}. Cost: {r['berries']} berries.")
                st.plotly_chart(network_figure(ports, legs, zones, set(r["leg_ids"]), roles, height=380), width="stretch", theme=None, key="opt_milp_map")
                if st.button("Add to scenario comparison"):
                    if routes:
                        save_run("Baseline: fastest route at cruising speed", "Baseline", routes[0], ROUTE_KEYS)
                    save_run(f"MILP {mode}: {r['corridor']}", "MILP", r, MILP_KEYS, plan=r["leg_plan"])
                    st.toast("Saved with a baseline. Compare them on the Scenario Analysis page.")
        elif saved:
            st.caption("Settings changed since the last run. Press the button to solve again.")


run(main)
