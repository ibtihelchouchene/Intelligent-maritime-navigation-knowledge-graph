# Grand Line: Intelligent Maritime Navigation Dashboard

A decision-support dashboard for passenger-ship voyages across a fictional, One Piece-inspired Grand Line.
It couples a **Neo4j knowledge graph** of ships, ports, routes, regulations and weather zones with
**multi-objective route evaluation** and a **MILP speed and refuelling model** (OR-Tools), and presents both
in an interactive **Streamlit** dashboard.

> Fan-inspired academic project. One Piece is the property of Eiichiro Oda, Shueisha and Toei Animation.
> This repository contains no official artwork, logos or character images. All illustrations are original,
> and the data is a synthetic benchmark.

<!-- Add screenshots to docs/screenshots/ and uncomment:
![Command Center](docs/screenshots/command-center.png)
![Maritime Map](docs/screenshots/maritime-map.png)
-->

## What it does

| Page | Purpose |
|---|---|
| Command Center | Fleet, port, route, regulation and alert counts; network overview; stored optimization results; current voyage |
| Vessels | Technical profile of each ship (only the fields stored in Neo4j), equipment, port draft compatibility |
| Maritime Map | An illustrated world map and the Neo4j knowledge graph side by side, synchronised; passage comparison |
| Weather & Regulations | Hazards, conditions, regulations per vessel, Critical / Warning / Info alerts, storm simulation |
| Voyage Optimizer | Five-objective route comparison with adjustable weights; MILP speed and refuelling plan |
| Scenario Analysis | Baseline against alternatives: table, bar charts, radar, fuel analysis, speed profile |

A page-by-page walkthrough is in [docs/DASHBOARD_GUIDE.md](docs/DASHBOARD_GUIDE.md).

## Architecture

```
Neo4j AuraDB
    |  read-only, parameterised Cypher
python/kg/              connection and queries
    |
python/services/        integration layer: alerts, route evaluation, MILP wrapper
    |        \
    |         optimize_voyage.py, optimize_milp.py   (the original optimizers, used unchanged)
    |
python/views/ + ui/     Streamlit pages, theme, charts, world-map and graph component
```

The optimization engine stays independent of the interface. The integration layer in `services/voyages.py`
adds three things on top of the original modules, without editing them:

1. It removes legs that cross a zone whose hard regulation requires equipment the ship lacks, even if some port sells that equipment (neither optimizer buys equipment mid-route).
2. It labels routes by their real legs instead of the engine's two-corridor label.
3. It offers a clearly marked **simulated** switch that turns off conditional access bans (for example the Buster Call ban) on a copy of the network.

## Repository structure

```
.
├── README.md
├── requirements.txt
├── Dashboarddemo.mp4
├── .gitignore
├── .streamlit/config.toml        dashboard theme
├── cypher/                       schema, node, relationship and expansion scripts
├── docs/
│   ├── DASHBOARD_GUIDE.md
│   └── screenshots/
└── python/
    ├── app.py                    dashboard entry point
    ├── check_graph.py            read-only smoke test of every dashboard query
    ├── .env.example              copy to .env
    ├── kg/                       Neo4j connection and queries
    ├── services/                 alerts and optimizer integration
    ├── ui/                       theme, charts, data access, world-map component wrapper
    ├── views/                    one file per dashboard page
    ├── components/dual_map/      Leaflet map and graph component (HTML and JavaScript)
    ├── assets/brand/             optional: your own logo images (git-ignored)
    └── apply_schema.py, run_nodes.py, run_relationships.py, run_expansion.py, validate_graph.py,
        verify_aura.py, run_competency_queries.py, optimize_voyage.py, optimize_milp.py,
        simulate_disruptions.py, export_and_writeback.py     the original graph and optimization scripts
```

If your loader scripts read the `.cypher` files from `python/`, keep them there. The dashboard does not read them.

## Getting started

Requirements: Python 3.11 or newer, Git, and a Neo4j 5 database (AuraDB works).

**1. Clone and create an environment**

```powershell
git clone https://github.com/<your-user>/<your-repo>.git
cd <your-repo>
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # PowerShell. Git Bash: source .venv/Scripts/activate. macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

**2. Configure the database**

```powershell
Copy-Item python\.env.example python\.env     # then edit python\.env with your credentials
```

**3. Build the graph** (skip if your database is already loaded). Run in this order:

```powershell
python python\apply_schema.py
python python\run_nodes.py
python python\run_relationships.py
python python\run_expansion.py
python python\validate_graph.py
```

The benchmark network has 38 nodes and 70 relationships. `python\export_and_writeback.py` can then write two
optimized voyages back to the graph.

**4. Check the dashboard's queries, then start it**

```powershell
python python\check_graph.py
streamlit run python\app.py
```

If `streamlit` is not found, use `python -m streamlit run python\app.py`. The dashboard opens at http://localhost:8501.
The Maritime Map page loads Leaflet and vis-network from a CDN, so it needs an internet connection.

## Data and honesty notes

- The graph is a **synthetic benchmark**. It holds no timestamped weather observations, so weather values are labelled benchmark data. The storm slider is a clearly marked simulation.
- Times and fuel on route pages are **estimates at cruising speed**. MILP results are model optima that assume a 2 h refuel stop and 2.5 berries per fuel unit, which are constants in `optimize_milp.py`, not graph data.
- Port coordinates in the graph are schematic. The world map scales them onto an illustrated layout; leg distances always come from the graph.
- Units for fuel, wave height and similar fields are not stored in the graph, so the dashboard does not invent them.

## Limitations

- The five optimization objectives are those of the original engine: time, fuel (CO2 follows fuel), discomfort, safety risk and cost. Distance is reported but is not optimized.
- The MILP optimizes time or fuel, not a weighted blend of all five objectives.
- Weather zones and regulations have no map position in the data, so on the map they highlight their related ports and legs.
- Optimization results are not written back to Neo4j from the dashboard.

## Author

_Add your name, course and supervisor here._
