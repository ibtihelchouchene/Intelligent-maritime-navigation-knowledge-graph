"""Optional real map image: your own file, with port positions that you place yourself."""
import base64
import io
import json
from pathlib import Path

import streamlit as st
from PIL import Image

ASSETS = Path(__file__).resolve().parent.parent / "assets"
POSITIONS = ASSETS / "port_positions.json"
TYPES = ["png", "jpg", "jpeg", "webp"]


def find_image():
    return next((p for p in sorted(ASSETS.glob("grand_line_map.*")) if p.suffix[1:].lower() in TYPES), None)


@st.cache_data(show_spinner="Loading the map image...")
def load(path: str, mtime: float) -> dict:
    img = Image.open(path).convert("RGB")
    img.thumbnail((1600, 1600))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return {"uri": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), "w": img.width, "h": img.height}


def map_layer(ports: list[dict]):
    """Shows the map panel. Returns (background, positions), or (None, None) to use the schematic chart."""
    with st.expander("Use a real map image (your own file)"):
        up = st.file_uploader("Upload a map image", type=TYPES)
        if up:
            ASSETS.mkdir(exist_ok=True)
            target = ASSETS / f"grand_line_map{Path(up.name).suffix.lower()}"
            if not target.exists() or target.read_bytes() != up.getvalue():
                for old in ASSETS.glob("grand_line_map.*"):
                    old.unlink()
                target.write_bytes(up.getvalue())
        img = find_image()
        if img is None:
            st.caption("No map yet. Upload one here, or save it as python/assets/grand_line_map.png.")
            return None, None
        use = st.checkbox("Draw ports and legs on the map image", value=True)
        saved = json.loads(POSITIONS.read_text()) if POSITIONS.exists() else {}
        st.caption("Drag each port to where it belongs on your map. Starting positions are only a spread-out default.")
        pos, cols = {}, st.columns(2)
        for i, p in enumerate(ports):
            fx, fy = saved.get(p["port_id"], [(i + 1) / (len(ports) + 1), 0.5])
            with cols[i % 2]:
                x = st.slider(f"{p['name']}: from left (%)", 0.0, 100.0, round(fx * 100, 1), 0.5, key=f"px_{p['port_id']}")
                y = st.slider(f"{p['name']}: from top (%)", 0.0, 100.0, round(fy * 100, 1), 0.5, key=f"py_{p['port_id']}")
            pos[p["port_id"]] = [x / 100, y / 100]
        if st.button("Save positions"):
            POSITIONS.write_text(json.dumps(pos, indent=1))
            st.success("Saved to python/assets/port_positions.json")
    return (load(str(img), img.stat().st_mtime), pos) if use else (None, None)
