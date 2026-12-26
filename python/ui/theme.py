"""Grand Line visual identity: palette, CSS, Plotly template and small HTML components."""
from html import escape
from urllib.parse import quote

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from ui.art import CREW, SHIP, custom, uri

NAVY, MARINE, TURQUOISE = "#0B1F33", "#123C56", "#21B6B7"
PARCHMENT, GOLD, WHITE, RED = "#E8D9B5", "#D6A84F", "#F5F7FA", "#D9534F"

# Original artwork: a compass rose and a parchment grain texture (no anime assets).
COMPASS = (
    f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100' fill='none' stroke='{GOLD}' stroke-width='1.2'>"
    "<circle cx='50' cy='50' r='46'/><circle cx='50' cy='50' r='41' stroke-width='.6' stroke-dasharray='1 3.2'/>"
    f"<path d='M50 6 58 42 94 50 58 58 50 94 42 58 6 50 42 42Z' fill='{GOLD}' fill-opacity='.22'/>"
    f"<path d='M50 6 58 42 42 42Z' fill='{TURQUOISE}' stroke='none'/>"
    f"<circle cx='50' cy='50' r='3.5' fill='{NAVY}'/></svg>"
)
GRAIN = (
    "<svg xmlns='http://www.w3.org/2000/svg' width='160' height='160'><filter id='n'>"
    "<feTurbulence type='fractalNoise' baseFrequency='.8' numOctaves='2'/>"
    "<feColorMatrix values='0 0 0 0 .45 0 0 0 0 .35 0 0 0 0 .2 0 0 0 .22 0'/></filter>"
    "<rect width='100%' height='100%' filter='url(#n)'/></svg>"
)


def _uri(svg: str) -> str:
    return 'url("data:image/svg+xml,' + quote(svg) + '")'


CSS = """
.stApp{background:radial-gradient(ellipse at 15% 0%,#14506b55,transparent 55%),linear-gradient(rgba(33,182,183,.045) 1px,transparent 1px) 0 0/56px 56px,linear-gradient(90deg,rgba(33,182,183,.045) 1px,transparent 1px) 0 0/56px 56px,var(--navy)}
.stApp::after{content:"";position:fixed;right:-120px;bottom:-120px;width:460px;height:460px;background:var(--compass) center/contain no-repeat;opacity:.07;pointer-events:none}
h1,h2,h3{font-family:Cinzel,Georgia,serif!important;letter-spacing:.03em;color:var(--parchment)}
[data-testid=stHeader]{background:transparent}
[data-testid=stSidebar]{background:linear-gradient(180deg,#0d2a42,var(--navy));border-right:1px solid #d6a84f40}
[data-testid=stSidebarNav]::before{content:"GRAND LINE";display:block;padding:1.1rem 0 .3rem 4.7rem;min-height:3.4rem;background:var(--ship) .8rem .8rem/3.3rem no-repeat;font:700 1.2rem/1.9 Cinzel,Georgia,serif;letter-spacing:.14em;color:var(--parchment)}
[data-testid=stSidebarNav] a{border-radius:8px}
[data-testid=stSidebarNav] a[aria-current=page]{background:#21b6b722;border-left:3px solid var(--gold)}
[data-testid=stVerticalBlockBorderWrapper]{border:1px solid #d6a84f40!important;border-radius:12px;background:#123c5666}
.gl-head{position:relative;overflow-x:clip;display:flex;gap:1rem;align-items:center;padding:.4rem 0 1rem;margin-bottom:1.2rem;border-bottom:1px solid #d6a84f66}
.gl-head i{width:3.4rem;height:3.4rem;flex:none;background:var(--compass) center/contain no-repeat}
.gl-head h1{margin:0;padding:0;font-size:1.9rem}
.gl-head p{margin:.1rem 0 0;color:#f5f7facc}
.gl-kpi{background:linear-gradient(160deg,var(--marine),#0f3350);border:1px solid #d6a84f40;border-top:3px solid var(--gold);border-radius:12px;padding:.9rem 1.1rem;height:100%}
.gl-kpi.ok{border-top-color:var(--turquoise)}
.gl-kpi.crit{border-top-color:var(--red)}
.gl-kpi-label{font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:var(--turquoise)}
.gl-kpi-value{font:700 2.1rem/1.25 Cinzel,Georgia,serif;color:var(--white)}
.gl-kpi-hint{font-size:.78rem;color:#f5f7facc;min-height:1.1rem}
.gl-parch{background:var(--grain),linear-gradient(160deg,#efe2c2,var(--parchment));color:var(--navy);border:1px solid var(--gold);border-radius:12px;padding:1rem 1.3rem;margin-top:1rem}
.gl-parch h4{font-family:Cinzel,Georgia,serif;margin:0 0 .4rem;color:#5a4318}
.gl-parch li{margin:.15rem 0}
.gl-chip{display:inline-block;padding:.15rem .7rem;border-radius:99px;font-size:.78rem;font-weight:600;border:1px solid}
.gl-chip.ok{color:var(--turquoise);border-color:var(--turquoise);background:#21b6b71a}
.gl-chip.warn{color:var(--gold);border-color:var(--gold);background:#d6a84f1a}
.gl-chip.crit{color:#ff9b97;border-color:var(--red);background:#d9534f22}
.gl-head::after{content:"";position:absolute;left:-60px;bottom:-17px;width:52px;height:34px;background:var(--ship) center/contain no-repeat;animation:gl-sail 32s linear infinite,gl-bob 3s ease-in-out infinite}
@keyframes gl-sail{to{left:100%}}
@keyframes gl-bob{50%{transform:translateY(-3px) rotate(-2deg)}}
.gl-kpi{transition:transform .2s,box-shadow .2s}
.gl-kpi:hover{transform:translateY(-3px);box-shadow:0 8px 20px #0008}
.gl-poster{position:relative;text-align:center;border:3px double #8a6d2f;padding-top:.8rem}
.gl-poster i{display:block;height:54px;background:var(--ship) center/contain no-repeat;filter:brightness(.45)}
.gl-poster-ship{font:700 1.3rem Cinzel,Georgia,serif}
.gl-poster-meta{margin-top:.4rem;font-size:.8rem;opacity:.8}
@media(prefers-reduced-motion:reduce){.gl-head::after{animation:none;left:calc(100% - 70px)}.gl-kpi{transition:none}}
@media(max-width:640px){.gl-head h1{font-size:1.4rem}.gl-kpi-value{font-size:1.7rem}}
"""

pio.templates["grand_line"] = go.layout.Template(layout=dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color=WHITE, family="Inter, Segoe UI, sans-serif"),
    colorway=[TURQUOISE, GOLD, PARCHMENT, RED, "#6FA8DC", "#9AD1D4"],
    xaxis=dict(gridcolor="rgba(245,247,250,.08)", zerolinecolor="rgba(245,247,250,.2)"),
    yaxis=dict(gridcolor="rgba(245,247,250,.08)", zerolinecolor="rgba(245,247,250,.2)"),
    margin=dict(l=40, r=20, t=50, b=40),
))
pio.templates.default = "grand_line"  # use st.plotly_chart(fig, theme=None) so Streamlit keeps it


def apply_theme() -> None:
    root = (f":root{{--navy:{NAVY};--marine:{MARINE};--turquoise:{TURQUOISE};--parchment:{PARCHMENT};"
            f"--gold:{GOLD};--white:{WHITE};--red:{RED};--compass:{_uri(COMPASS)};--ship:{custom('ship') or uri(SHIP)};--grain:{_uri(GRAIN)}}}")
    font = "@import url('https://fonts.googleapis.com/css2?family=Cinzel:wght@600;700&display=swap');"
    css = "".join(line.strip() for line in CSS.splitlines())
    st.markdown(f"<style>{font}{root}{css}</style>", unsafe_allow_html=True)


EMBLEMS = {"Grand Line Command Center": "captain", "Vessel Database": "shipwright", "Maritime Map": "navigator",
            "Weather & Regulatory Intelligence": "lookout", "Voyage Optimization Engine": "strategist",
            "Performance Analysis & Scenarios": "archivist"}


def page_header(title: str, subtitle: str) -> None:
    role = EMBLEMS.get(title)
    style = f" style='background-image:{custom('crew_' + role) or uri(CREW[role])}'" if role else ""
    st.markdown(f"<div class='gl-head'><i{style}></i><div><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div></div>",
                unsafe_allow_html=True)


def kpi_card(label: str, value, hint: str = "", tone: str = "default") -> None:
    st.markdown(f"<div class='gl-kpi {tone}'><div class='gl-kpi-label'>{escape(label)}</div>"
                f"<div class='gl-kpi-value'>{escape(str(value))}</div><div class='gl-kpi-hint'>{escape(hint)}</div></div>",
                unsafe_allow_html=True)


def kpi_row(items: list[tuple]) -> None:
    """items: (label, value, hint, tone) tuples; hint and tone are optional."""
    for col, item in zip(st.columns(len(items)), items):
        with col:
            kpi_card(*item)


def chip(text: str, tone: str = "ok") -> str:
    """HTML for a status pill: tone is ok, warn or crit."""
    return f"<span class='gl-chip {tone}'>{escape(text)}</span>"


def coming_soon(phase: int, items: list[str]) -> None:
    li = "".join(f"<li>{escape(i)}</li>" for i in items)
    st.markdown(f"<div class='gl-parch'><h4>Arriving in Phase {phase}</h4><ul>{li}</ul></div>", unsafe_allow_html=True)


def poster(ship: str, route: str, nm: float, hours: float) -> None:
    """Parchment voyage notice (original design)."""
    st.markdown(f"<div class='gl-parch gl-poster'><i></i><h4>VOYAGE NOTICE</h4><div class='gl-poster-ship'>{escape(ship)}</div>"
                f"<div>{escape(route)}</div><div class='gl-poster-meta'>{nm:.0f} nm, about {hours:.1f} h at cruising speed (estimated)</div></div>",
                unsafe_allow_html=True)
