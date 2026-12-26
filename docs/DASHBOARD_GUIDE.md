# Dashboard guide

Start the dashboard with `streamlit run python/app.py` from the project root. The sidebar shows the six pages and a
connection badge (green when Neo4j is reachable). Values labelled **estimated**, **simulated** or **benchmark** are
model outputs on synthetic data, never measurements.

## 1. Command Center

- **KPI cards:** ships, ports, route legs (with the number of stored voyages), regulations, weather alerts and optimized voyages, read live from Neo4j.
- **Maritime network:** a schematic chart of ports and legs. Leg colour shows hazard exposure: red critical, gold high, turquoise none recorded.
- **Navigation alerts:** one line per hazard, with the severity stored in the graph.
- **Recent optimization results:** voyages written back to the graph. They carry no timestamp, so they are listed by name.
- **Current voyage:** the passage you last inspected on the Maritime Map.

## 2. Vessels

Pick a vessel to see its profile. Only fields that exist in Neo4j are shown. Below, the equipment table lists what
each item mitigates, and the compatibility list shows which ports the vessel's draft can enter. Minimum speed is not
stored in the graph; the MILP uses a 10 kn floor of its own.

## 3. Maritime Map

Two panels share one selection: the **illustrated world map** (left) and the **Neo4j knowledge graph** (right).

1. Choose a vessel, departure port, destination and, optionally, a required stop. The stop filters the candidate routes; it does not change the optimizer.
2. **Search** matches names in both views. An entity filter hides entity types in the graph and the map.
3. **Passages on the map** draws the shortest, fastest, lowest-fuel, safest, most comfortable and balanced passages as coloured stripes. If you ran the MILP for the same voyage on the optimizer page, it appears in orange. Click a legend-style stripe on the map to select it.
4. **Click anything.** A port, leg or passage on the map highlights its neighbours in the graph; a node in the graph highlights and opens its popup on the map. The details panel under the map then shows that entity's properties and relationships, read from Neo4j.
5. **Focus a passage in both views** highlights a route's legs, ports and relationships on both sides.
6. **Expand** a panel with its button, or change the panel height with the slider. Scroll to zoom and drag to pan.

Below the map: a table of the passages, key figures for the selected one, the hazards it crosses and its constraints.

Notes: the map is a stylised original illustration, not to scale. Ports are placed by scaling their database
coordinates; Sabaody and Fish-Man Island are 4 nm apart in the data, so one marker is nudged for legibility. Weather
zones and regulations have no position, so selecting them highlights their related ports and legs.

## 4. Weather & Regulations

- **Alerts:** Critical, Warning and Info. Weather alerts come from the hazard severity in the graph. Regulation alerts depend on the selected vessel: Critical if its type is banned, Warning if it lacks required equipment, Info otherwise.
- **Weather conditions:** wind, waves, visibility, sea current and difficulty per zone, the legs each zone crosses, and a chart you can switch between conditions.
- **Storm slider (simulation):** multiplies wind, waves and hazard scores and divides visibility. Hazards whose scaled score reaches the next severity band of the graph's own ratings raise alerts marked SIMULATED. Nothing is written to the database.
- **Regulations:** filter by restricted zones, port requirements or prohibitions. The last column shows the effect on the selected vessel. A condition such as `active_buster_call` is shown when the regulation has one.

## 5. Voyage Optimizer

Choose a vessel, departure and destination. The switch **Apply conditional regulations** turns off conditional bans
(simulated scenario, on a copy of the network).

**Route comparison tab:** every feasible route is evaluated at cruising speed on five criteria (time, fuel and CO2,
discomfort, safety risk, cost) and tagged Pareto-optimal or dominated. The engine's stakeholder profiles are listed,
and five sliders let you set your own weights (they are normalised). The recommendation is the engine's own
min-max weighted score over the Pareto routes; lower is better.

**MILP tab:** choose minimum time or minimum fuel, the speed range and step, whether refuelling is allowed and an
optional deadline, then press **Run MILP optimization**. The result shows time, distance, fuel, CO2, risk, discomfort,
the speed on each leg and the port services used. Refuel time (2 h) and fuel price (2.5 berries per unit) are
constants in `optimize_milp.py`.

Both tabs can save results for the Scenario Analysis page.

## 6. Scenario Analysis

Pick a voyage. The page builds a **baseline** (the fastest route at cruising speed) and alternatives (shortest, lowest
fuel, safest, most comfortable, balanced). A button adds two MILP optima. Tabs:

- **Table:** all indicators with percent change against the reference and whether the voyage fits one fuel tank.
- **Comparison charts:** six bar charts.
- **Radar:** relative scores, where 1 is the best of the scenarios shown on that axis. Comfort is the inverse of discomfort.
- **Fuel and CO2:** fuel per scenario against tank capacity. CO2 is fuel times the vessel's emission factor.
- **Speed profile:** speed along the voyage. Cruising-speed scenarios sail at constant speed; MILP scenarios use per-leg speeds.

## Customising

Put your own images (PNG, JPG, WebP or SVG) in `python/assets/brand/` using the names in the README there, and restart
the app. Use only images you have the right to use. They are git-ignored by default.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `streamlit: command not found` | Use `python -m streamlit run python/app.py` with the virtual environment active |
| `ImportError: cannot import name ...` after updating files | Stop the app with Ctrl+C and start it again; Streamlit caches imported modules |
| "Knowledge graph unavailable" | Check `python/.env`; a free AuraDB instance pauses when idle, so resume it in the Aura console |
| Maritime Map panels are blank | The page loads Leaflet and vis-network from a CDN; check your internet connection |
| `StreamlitDuplicateElementId` | Two identical charts on one page; give each `st.plotly_chart` a unique `key` |
| `python check_graph.py` reports a different count | The graph differs from the 38-node benchmark; rerun the loader scripts |
