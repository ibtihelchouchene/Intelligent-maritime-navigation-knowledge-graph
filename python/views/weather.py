from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from services.alerts import ORDER, as_list, build_alerts, simulate_alerts, status_of, zone_severity
from ui import data
from ui.charts import LEG_COLOR
from ui.state import run
from ui.theme import chip, kpi_row, page_header

page_header("Weather & Regulatory Intelligence", "Hazards, restrictions and alerts by severity")
TONE = {"Critical": "crit", "Warning": "warn", "Info": "ok"}
FIELDS = {"wind_speed": "Wind speed", "wave_height": "Wave height", "visibility": "Visibility (fog)",
          "sea_current_speed": "Sea current speed", "navigation_difficulty": "Navigation difficulty"}


def zone_value(z, key):
    if key == "risk_score":
        s = [h["base_risk"] * h["risk_multiplier"] for h in z["hazards"]
             if h["base_risk"] is not None and h["risk_multiplier"] is not None]
        return max(s) if s else None
    return z.get(key)


def main(d):
    st.markdown("<div class='gl-parch'><h4>Data basis</h4>The graph holds no timestamped observations, so every weather "
                "value here is benchmark (synthetic) data. The storm slider is a simulation: it rescales values and adds simulated alerts "
                "and never touches the database.</div>", unsafe_allow_html=True)
    ships, zones = data.ships(d), data.zones(d)
    if not ships:
        st.info("No ships found in the graph.")
        return
    c1, c2 = st.columns([1, 2])
    ship = c1.selectbox("Vessel (for vessel-specific rules)", ships, format_func=lambda s: s["name"])
    k = c2.slider("Simulated storm intensity", 1.0, 3.0, 1.0, 0.1,
                  help="Scales wind, waves and hazard scores up and visibility down. Hazards that cross the next severity band raise simulated alerts.")
    regs = data.regulations(d, ship["ship_id"])
    equipment = {e["equipment"] for e in data.ship_equipment(d, ship["ship_id"]) if e.get("status") == "active"}
    alerts = sorted(build_alerts(zones, regs, ship, equipment) + simulate_alerts(zones, k), key=lambda a: ORDER[a['level']])
    count = lambda level: sum(a["level"] == level for a in alerts)
    sim = lambda level: f"incl. {sum(a['level'] == level and a['source'] == 'Simulation' for a in alerts)} simulated" if k > 1 else ""
    kpi_row([("Critical alerts", count("Critical"), sim("Critical"), "crit"), ("Warnings", count("Warning"), sim("Warning")),
             ("Informational", count("Info"), "", "ok")])
    scale = {"wind_speed": k, "wave_height": k, "visibility": 1 / k}
    t_alerts, t_weather, t_regs = st.tabs(["Alerts", "Weather conditions", "Regulations"])

    with t_alerts:
        if k > 1:
            st.info(f"Simulation active (x{k:.1f}): alerts marked SIMULATED come from the storm slider, not from the graph.")
        shown = st.multiselect("Show levels", list(TONE), default=list(TONE))
        for a in alerts:
            if a["level"] in shown:
                st.markdown(f"{chip(a['level'], TONE[a['level']])} <b>{escape(a['title'])}</b> "
                            f"<small>({a['source']})</small><br>{escape(a['detail'])}", unsafe_allow_html=True)
        st.caption("Levels come from the graph: hazard severity, access bans and equipment mandates. "
                   "None of them is a live observation.")

    with t_weather:
        rows = []
        for z in zones:
            row = {"Zone": z["name"], "Region": z.get("region"), "Data basis": f"Benchmark ({z.get('data_origin', 'unknown')})"}
            row.update({label: z[key] for key, label in FIELDS.items() if key in z})
            if k != 1.0:
                row.update({f"{FIELDS[key]} (simulated)": round(z[key] * f, 2) for key, f in scale.items() if key in z})
            row["Legs crossed"] = ", ".join(x["leg"] for x in z["legs"]) or "none"
            rows.append(row)
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        label = {**FIELDS, "risk_score": "Hazard risk score (base risk x local multiplier)"}
        key = st.selectbox("Chart condition", [*(x for x in FIELDS if any(x in z for z in zones)), "risk_score"],
                           format_func=label.get)
        f = {**scale, "risk_score": k}.get(key, 1.0)
        names, base = [z["name"] for z in zones], [zone_value(z, key) for z in zones]
        colors = [LEG_COLOR[zone_severity(z)] for z in zones]
        fig = go.Figure(go.Bar(name="Benchmark", x=names, y=base, marker_color="rgba(245,247,250,.35)" if f != 1.0 else colors))
        if f != 1.0:
            fig.add_trace(go.Bar(name="Simulated", x=names, y=[None if v is None else v * f for v in base], marker_color=colors))
        top = max((v for v in base if v is not None), default=1) * (3 if key != "visibility" else 1) * 1.1
        fig.update_layout(barmode="group", height=340, yaxis_range=[0, top],
                          title=label[key] + (f" (SIMULATED x{k:.1f})" if f != 1.0 else " (benchmark)"))
        st.plotly_chart(fig, width="stretch", theme=None)
        st.caption("Bar colour = worst hazard in the zone (red critical, gold high, turquoise none). "
                   "Units are not stored in the graph.")

    with t_regs:
        scope = st.selectbox("Scope", ["All", "Restricted zones", "Port requirements", "Navigation prohibitions"])
        kinds = lambda r: {t["kind"] for t in r["applies_to"]}
        keep = {"All": lambda r: True, "Restricted zones": lambda r: "WeatherZone" in kinds(r),
                "Port requirements": lambda r: "Port" in kinds(r),
                "Navigation prohibitions": lambda r: bool(as_list(r.get("banned_ship_types")))}[scope]
        rows = []
        for r in filter(keep, regs):
            rows.append({
                "Regulation": r["name"], "Type": r.get("regulation_type"), "Hard constraint": r.get("is_hard_constraint"),
                "Applies to": "; ".join(f"{'Zone' if t['kind'] == 'WeatherZone' else t['kind']}: {t['name']}"
                                        for t in r["applies_to"]) or "network-wide",
                "Requires": ", ".join(r["requires"]) or "-", "Bans": ", ".join(as_list(r.get("banned_ship_types"))) or "-",
                "Penalty cost": r.get("penalty_cost"), "Condition": r.get("effective_condition") or "-",
                ship["name"]: status_of(r, ship, equipment)[0]})
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        else:
            st.info("No regulations in this scope.")
        st.caption("The last column shows how each rule affects the selected vessel.")


run(main)
