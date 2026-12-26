"""One Piece world map (Leaflet) + Neo4j knowledge graph (vis-network) in one synchronised component."""
import hashlib
import json
from html import escape
from pathlib import Path
from urllib.parse import quote

import streamlit.components.v1 as components

from ui.charts import _arc, leg_severity
from ui.theme import COMPASS, GOLD, PARCHMENT

W, H, RED_X, GL_Y = 2000, 1100, 1000, 550
_component = components.declare_component(
    "grand_line_dual_map", path=str(Path(__file__).resolve().parent.parent / "components" / "dual_map"))


def positions(ports):
    """Database lat/lon scaled linearly onto the Paradise half of the illustrated Grand Line. Nothing is invented."""
    pts = {p["port_id"]: (p["longitude"], p["latitude"]) for p in ports
           if p.get("longitude") is not None and p.get("latitude") is not None}
    if not pts:
        return {}
    xs, ys = [v[0] for v in pts.values()], [v[1] for v in pts.values()]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    pos = {i: (280 + (x - x0) / ((x1 - x0) or 1) * 680, GL_Y + ((y0 + y1) / 2 - y) / ((y1 - y0) or 1) * 120)
           for i, (x, y) in pts.items()}
    placed = []
    for i in pos:  # near-coincident ports are nudged apart so both stay clickable
        while any(abs(pos[i][0] - q[0]) < 45 and abs(pos[i][1] - q[1]) < 45 for q in placed):
            pos[i] = (pos[i][0], pos[i][1] + 50)
        placed.append(pos[i])
    return pos


def world_svg(pos):
    """Original, stylised illustration of the world layout. Not official artwork and not to scale."""
    gl, hq = GL_Y, GL_Y - 170

    def txt(x, y, s, size=54, op=0.4, extra=""):
        return (f"<text x='{x}' y='{y}' text-anchor='middle' font-family='Georgia,serif' font-size='{size}' "
                f"letter-spacing='10' fill='{PARCHMENT}' fill-opacity='{op}' {extra}>{s}</text>")

    body = []
    for label, x, y, c in [("NORTH BLUE", 0, 0, "#2b6f8f"), ("EAST BLUE", RED_X + 55, 0, "#2f8f7f"),
                           ("WEST BLUE", 0, gl + 170, "#3a5f9f"), ("SOUTH BLUE", RED_X + 55, gl + 170, "#2a7aa0")]:
        w, h = (RED_X - 55 if x == 0 else W - RED_X - 55), (hq if y == 0 else H - y)
        body += [f"<rect x='{x}' y='{y}' width='{w}' height='{h}' fill='{c}' fill-opacity='.3'/>", txt(x + w / 2, y + h / 2, label)]
    for y in (hq, gl + 110):
        body += [f"<rect x='0' y='{y}' width='{W}' height='60' fill='url(#stip)' stroke='#b9c6c9' stroke-opacity='.6' "
                 "stroke-dasharray='14 10' stroke-width='3'/>", txt(380, y + 42, "CALM BELT", 30, .6), txt(1620, y + 42, "CALM BELT", 30, .6)]
    body += [f"<rect x='0' y='{gl - 90}' width='{W}' height='180' fill='url(#gl)' stroke='{GOLD}' stroke-width='3' stroke-dasharray='22 12'/>",
             txt(520, gl - 105, "THE GRAND LINE: PARADISE", 30, .85), txt(1500, gl - 105, "NEW WORLD", 30, .85),
             f"<rect x='{RED_X - 55}' y='0' width='110' height='{H}' fill='url(#rock)' stroke='{GOLD}' stroke-width='4'/>",
             f"<rect x='0' y='0' width='34' height='{H}' fill='url(#rock)'/><rect x='{W - 34}' y='0' width='34' height='{H}' fill='url(#rock)'/>",
             txt(RED_X, 330, "RED LINE", 44, .9, f"transform='rotate(-90 {RED_X} 330)'")]
    for x, y in pos.values():
        body.append(f"<g transform='translate({x:.0f},{y:.0f})'><ellipse rx='46' ry='28' fill='#caa968' stroke='#8a6d2f' stroke-width='3'/>"
                    "<ellipse rx='30' ry='17' cy='-3' fill='#5f8f5a'/></g>")
    body += [f"<g transform='translate({RED_X},90)'><path d='M-34 24V-8l12 9 10-22 12 22 12-22 10 22 12-9V24Z' fill='{PARCHMENT}' stroke='#8a6d2f' stroke-width='3'/></g>",
             f"<g transform='translate(70,{gl})'><path d='M-30 26 0 -34 30 26Z' fill='#7a6a55' stroke='{PARCHMENT}' stroke-width='3'/></g>",
             COMPASS.replace("<svg ", "<svg x='1790' y='900' width='170' height='170' ", 1),
             "<text x='60' y='1070' font-family='Georgia,serif' font-size='20' fill='#E8D9B5' fill-opacity='.7'>"
             "Stylised original illustration. Not official artwork, not to scale.</text>"]
    defs = ("<defs><linearGradient id='sea' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#0e3a5a'/><stop offset='1' stop-color='#082238'/></linearGradient>"
            "<linearGradient id='gl' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#21B6B7' stop-opacity='.1'/><stop offset='.5' stop-color='#21B6B7' stop-opacity='.38'/><stop offset='1' stop-color='#21B6B7' stop-opacity='.1'/></linearGradient>"
            "<linearGradient id='rock' x1='0' x2='1'><stop offset='0' stop-color='#6f2b22'/><stop offset='.5' stop-color='#a4503d'/><stop offset='1' stop-color='#6f2b22'/></linearGradient>"
            "<pattern id='waves' width='60' height='24' patternUnits='userSpaceOnUse'><path d='M0 12q15-12 30 0t30 0' fill='none' stroke='#21B6B7' stroke-opacity='.12' stroke-width='2'/></pattern>"
            "<pattern id='stip' width='14' height='14' patternUnits='userSpaceOnUse'><circle cx='3' cy='3' r='1.6' fill='#b9c6c9' fill-opacity='.55'/><circle cx='10' cy='9' r='1.2' fill='#b9c6c9' fill-opacity='.45'/></pattern></defs>")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {W} {H}' width='{W}' height='{H}'>{defs}"
            f"<rect width='{W}' height='{H}' fill='url(#sea)'/><rect width='{W}' height='{H}' fill='url(#waves)'/>{''.join(body)}"
            f"<rect x='6' y='6' width='{W - 12}' height='{H - 12}' fill='none' stroke='{GOLD}' stroke-width='8'/></svg>")


def _rows(title, pairs):
    return f"<b>{escape(str(title))}</b><br>" + "<br>".join(f"{escape(k)}: {escape(str(v))}" for k, v in pairs if v not in (None, "", []))


def dual_map(ports, legs, zones, nodes, edges, passages, kinds, search, focus_legs, focus_name, height):
    """Renders both panels. Returns the latest selection made in either one, or None."""
    pos = positions(ports)
    ll = lambda x, y: [H - y, x]
    places = [dict(id=p["port_id"], name=p["name"], kind="Port", ll=ll(*pos[p["port_id"]]),
                   html=_rows(p["name"], [("Max draft", p.get("max_draft")), ("Docking fee", p.get("docking_fee")),
                                          ("Turnaround (h)", p.get("min_turnaround_hours")),
                                          ("Services", ", ".join(s["service"] for s in p.get("services", [])))])
                   + "<br><i>Position scaled from the database coordinates.</i>")
              for p in ports if p["port_id"] in pos]
    places += [dict(id="LM_MARY_GEOISE", name="Mary Geoise", kind="Landmark", ll=ll(RED_X, 90),
                    html="<b>Mary Geoise</b><br>Landmark of the illustration. Not in the knowledge graph."),
               dict(id="LM_REVERSE_MOUNTAIN", name="Reverse Mountain", kind="Landmark", ll=ll(70, GL_Y),
                    html="<b>Reverse Mountain</b><br>Landmark of the illustration. Not in the knowledge graph.")]
    sev, groups, leg_items = leg_severity(zones), {}, []
    for leg in legs:
        if leg.get("orig_id") in pos and leg.get("dest_id") in pos:
            groups.setdefault(tuple(sorted((leg["orig_id"], leg["dest_id"]))), []).append(leg)
    for (a, b), group in groups.items():  # parallel legs are fanned out so they stay separate
        for k, leg in enumerate(group):
            x, y = _arc(pos[a], pos[b], (k - (len(group) - 1) / 2) * 0.35)
            leg_items.append(dict(id=leg["leg_id"], name=leg["name"], orig=leg["orig_id"], dest=leg["dest_id"],
                                  sev=sev.get(leg["leg_id"], 0), path=[[H - float(j), float(i)] for i, j in zip(x, y)],
                                  html=_rows(leg["name"], [("Distance (nm)", leg.get("distance")),
                                                           ("Navigation mode", leg.get("required_navigation_mode")),
                                                           ("Weather zones", ", ".join(z["zone"] for z in leg["zones"]))])))
    tip = lambda n: f"{n['kind']}: {n.get('name', n['id'])}\n" + "\n".join(
        f"{k}: {v}" for k, v in [(k, v) for k, v in n.items() if k not in ("id", "kind", "name")][:6])
    data = json.loads(json.dumps(dict(
        map=dict(uri="data:image/svg+xml;utf8," + quote(world_svg(pos)), w=W, h=H),
        places=places, legs=leg_items, passages=passages,
        nodes=[dict(id=n["id"], name=n.get("name", n["id"]), kind=n["kind"], tip=tip(n)) for n in nodes],
        edges=edges), default=str))
    return _component(data=data, hash=hashlib.md5(json.dumps(data, sort_keys=True).encode()).hexdigest(), kinds=kinds,
                      search=search or "", focus_legs=focus_legs or [], focus_name=focus_name or "",
                      focus_nonce=hashlib.md5(json.dumps(focus_legs or []).encode()).hexdigest(), height=height,
                      key="dual_map", default=None)
