"""Schematic nautical chart. No real-world basemap: benchmark coordinates are not real geography."""
import numpy as np
import plotly.graph_objects as go

from ui.theme import GOLD, NAVY, PARCHMENT, RED, TURQUOISE, WHITE

LEG_COLOR = {2: RED, 1: GOLD, 0: TURQUOISE}
ROLE_COLOR = {"Departure": TURQUOISE, "Arrival": WHITE, "Stop": PARCHMENT}
CAPTION = ("Schematic chart: positions are benchmark coordinates, not real geography; distances come from the legs. "
           "Leg colour: red = critical hazard, gold = high hazard, turquoise = none recorded.")


def leg_severity(zones: list[dict]) -> dict:
    rank = {"critical": 2, "high": 1}
    sev = {}
    for z in zones:
        top = max((rank.get(str(h["severity"]).lower(), 0) for h in z["hazards"]), default=0)
        for leg in z["legs"]:
            sev[leg["leg_id"]] = max(sev.get(leg["leg_id"], 0), top)
    return sev


def _arc(p, q, shift, n=24):
    (x0, y0), (x1, y1) = p, q
    cx, cy = (x0 + x1) / 2 - (y1 - y0) * shift, (y0 + y1) / 2 + (x1 - x0) * shift
    t = np.linspace(0, 1, n)
    return ((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1,
            (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1)


def network_figure(ports, legs, zones, highlight=(), roles=None, height=480, positions=None, background=None,
                   passages=None):
    passages = passages or []  # [{name, color, leg_ids}] drawn as nested coloured stripes
    highlight = set(highlight) | {i for p in passages for i in p["leg_ids"]}
    arcs = {}
    if positions and background:  # your own map image: positions are fractions of it, measured from the top-left
        W, H = background["w"], background["h"]
        xy = {pid: (fx * W, (1 - fy) * H) for pid, (fx, fy) in positions.items()}
    else:
        background = None
        xy = {p["port_id"]: (p["longitude"], p["latitude"]) for p in ports
              if p.get("latitude") is not None and p.get("longitude") is not None}
    sev, roles, fig, groups = leg_severity(zones), roles or {}, go.Figure(), {}
    for leg in legs:
        if leg.get("orig_id") in xy and leg.get("dest_id") in xy:
            groups.setdefault(tuple(sorted((leg["orig_id"], leg["dest_id"]))), []).append(leg)
    for (a, b), group in groups.items():  # parallel legs are fanned out so they do not overlap
        for k, leg in enumerate(group):
            x, y = _arc(xy[a], xy[b], (k - (len(group) - 1) / 2) * 0.35)
            arcs[leg["leg_id"]] = (x, y)
            on, dim = leg["leg_id"] in highlight and not passages, bool(highlight) and leg["leg_id"] not in highlight
            zone_names = ", ".join(z["zone"] for z in leg["zones"]) or "none"
            fig.add_trace(go.Scatter(
                x=x, y=y, mode="lines", showlegend=False, hoverinfo="text", opacity=0.25 if dim else 1,
                text=f"{leg['name']}<br>{leg['distance']:.0f} nm, {leg['required_navigation_mode']}<br>Zones: {zone_names}",
                line=dict(color=LEG_COLOR[sev.get(leg["leg_id"], 0)], width=6 if on else 2)))
    for i, p in enumerate(passages):  # widest first, so legs shared by several passages show every colour
        px, py = [], []
        for leg_id in p["leg_ids"]:
            if leg_id in arcs:
                px += [*arcs[leg_id][0], None]
                py += [*arcs[leg_id][1], None]
        fig.add_trace(go.Scatter(x=px, y=py, mode="lines", name=p["name"], hoverinfo="name",
                                 line=dict(color=p["color"], width=4 + 3 * (len(passages) - 1 - i))))
    ps = [p for p in ports if p["port_id"] in xy]
    fig.add_trace(go.Scatter(
        x=[xy[p["port_id"]][0] for p in ps], y=[xy[p["port_id"]][1] for p in ps],
        mode="markers", showlegend=False, hoverinfo="text",
        hovertext=[f"{p['name']}<br>Max draft {p.get('max_draft')}<br>Docking fee {p.get('docking_fee')}" for p in ps],
        marker=dict(size=[20 if p["port_id"] in roles else 13 for p in ps], line=dict(color=NAVY, width=2),
                    color=[ROLE_COLOR.get(roles.get(p["port_id"]), GOLD) for p in ps])))
    for p in ps:
        fig.add_annotation(x=xy[p["port_id"]][0], y=xy[p["port_id"]][1], text=p["name"], showarrow=False, yshift=18,
                           font=dict(color=PARCHMENT, size=12), bgcolor="rgba(11,31,51,.78)", borderpad=3)
    if background:
        fig.add_layout_image(dict(source=background["uri"], xref="x", yref="y", x=0, y=H, sizex=W, sizey=H,
                                  sizing="stretch", layer="below"))
        fig.update_xaxes(range=[0, W])
        fig.update_yaxes(range=[0, H])
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, scaleanchor="x")
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10), dragmode="pan", showlegend=bool(passages),
                      legend=dict(x=0.01, y=0.99, xanchor="left", yanchor="top", bgcolor="rgba(11,31,51,.75)"))
    return fig
