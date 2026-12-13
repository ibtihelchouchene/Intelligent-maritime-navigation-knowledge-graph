<div align="center">

# 🚢 Maritime Decision Support System

**Knowledge-graph reasoning and exact optimization for passenger-cruise voyage planning**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-AuraDB_%7C_Cypher_5-4581C3?logo=neo4j&logoColor=white)
![NetworkX](https://img.shields.io/badge/NetworkX-Pareto-orange)
![OR-Tools](https://img.shields.io/badge/OR--Tools-SCIP-4285F4?logo=google&logoColor=white)
![Poster](https://img.shields.io/badge/Scientific_Poster-%26_Figures-6A1B9A)

ESSAI, University of Carthage (Tunisia)

</div>

---

## Table of Contents

1. [Overview](#1-overview)
2. [Project Progression](#2-project-progression)
3. [Architecture](#3-architecture)
4. [Scientific Foundation](#4-scientific-foundation)
5. [Knowledge Graph Ontology and Cypher 5 Logic](#5-knowledge-graph-ontology-and-cypher-5-logic)
6. [Isomorphic Validation Testbed](#6-isomorphic-validation-testbed)
7. [Exact MILP Formulation](#7-exact-milp-formulation-or-tools-scip)
8. [Validation Benchmarks](#8-validation-benchmarks--live-shock-resilience)
9. [Python Graph Generation and Poster Visualizations](#9-python-graph-generation-and-poster-visualizations)
10. [Repository Structure and Setup](#10-repository-structure-and-setup)
11. [Real-World Deployment Roadmap](#11-deployment-roadmap-to-real-world-cruises)
12. [Academic Context](#12-academic-context)

---

## 1. Overview

This decision support system plans passenger-ship voyages under regulatory, physical, environmental and service constraints. Maritime knowledge lives in a Neo4j property graph. Cypher extracts the feasible subgraph for a given vessel, NetworkX screens routes for Pareto dominance, and OR-Tools SCIP optimizes speed, routing and refueling. Python scripts turn the results into the figures of the scientific poster.

## 2. Project Progression

| Stage | Scope |
| --- | --- |
| 1 | Ontology design and TBox auditing (42 constraints) |
| 2 | Cypher 5 feasibility pruning and 5-hop compliance inference |
| 3 | NetworkX 5-KPI Pareto screening |
| 4 | OR-Tools SCIP variable-speed MILP |
| 5 | Plan write-back, live shocks and rollback |
| 6 | Python figures and scientific poster |

## 3. Architecture

```mermaid
flowchart TD
    A[Neo4j AuraDB<br/>4-layer knowledge graph] --> B[Cypher 5<br/>feasible subgraph G_v]
    B --> C[NetworkX<br/>5-KPI Pareto screening]
    C --> D[OR-Tools SCIP<br/>variable-speed MILP]
    D --> E[AuraDB write-back<br/>voyage plans]
    E --> F[Live shocks and rollback]
    F --> A
    E --> G[Python visual analytics<br/>scientific poster]
    F --> G
```

## 4. Scientific Foundation

The architecture adapts the **Knowledge-Based Paradigm (KBP)** blueprint introduced for Air Traffic Control by:

> M. Deryck, T. Mitsikas, S. Almpani, P. Stefaneas, P. Frangos, I. Ouranos, H. Boley & J. Vennekens, *"Aligning, Interoperating, and Co-executing Air Traffic Control Rules Across PSOA RuleML and IDP"* (KU Leuven, NTUA Athens, Hellenic Civil Aviation Authority & University of New Brunswick).

| Deryck et al. (ATC) Principle | Maritime DSS Implementation | Verified Evidence |
| --- | --- | --- |
| Knowledge-Based Paradigm (KBP) | Decouple regulations, port depths, hazards and fleet specs in Neo4j AuraDB; extract the feasible subgraph via Cypher | 4/4 live shocks absorbed with 0 code edits |
| Ontology vs. instance validation | Strict TBox / ABox separation audited by 42 Neo4j schema constraints | 0 blocking errors; 4 documented epistemic gaps |
| Graph knowledge modeling | Native 4-layer property graph (9 classes, 12 relations) enabling multi-hop inference | 5-hop compliance chain injecting Sabaody (+72 h) |
| Optimization coupling | NetworkX 5-KPI Pareto screening + OR-Tools SCIP exact variable-speed MILP | -83.0% fuel/CO₂; 173.8 h single-tank optimum |
| Cross-engine consistency | End-to-end verification across Cypher pruning, NetworkX baseline, SCIP MILP and AuraDB write-back | 0.0 nm write-back drift; verified 40/80 rollback |

> **Scope note:** Rather than re-implementing the PSOA RuleML / IDP logic engines, this project transposes Deryck et al.'s declarative architecture into a modern data-engineering and Operations Research stack (Neo4j AuraDB + Cypher 5 + NetworkX + OR-Tools SCIP) capable of solving exact cubic fuel physics and real-time graph mutations.

## 5. Knowledge Graph Ontology and Cypher 5 Logic

The schema is structured into **4 ontological layers, 9 classes and 12 typed relationships**. The baseline graph holds 31 core operational entities (56 core links), and 40 nodes / 80 edges once auditable voyage plans are persisted.

### 5.1 Layers and Classes

| Layer | Classes | Operational Role |
| --- | --- | --- |
| Fleet | `Ship`, `Equipment` | Draft, fuel tank capacity, speed envelope (10–28 kn), certified onboard gear |
| Geography | `Port`, `Route`, `Leg` | Berth bathymetry (`max_draft`), dwell times, port fees, directed corridors and distances |
| Environment | `WeatherZone`, `NavigationHazard` | Fuel/discomfort multipliers, exposure ratios ($\rho_{e,z}$), hazard severity and risk scores |
| Governance & Ops | `Regulation`, `Service` | Active bans, sovereign transit taxes, mandatory equipment rules, technical port services |

### 5.2 Typed Relationships

| Semantic Family | Relationship Types | Function |
| --- | --- | --- |
| Navigation & Hazards (5) | `DEPARTS_FROM`, `ARRIVES_AT`, `CONTAINS_LEG`, `CROSSES`, `HAS_HAZARD` | Port-to-port connectivity, leg composition, weather exposure and hazard linkage |
| Governance & Rules (3) | `SUBJECT_TO`, `APPLIES_TO`, `REQUIRES` | Connects vessels, ports and zones to bans, transit taxes and equipment mandates |
| Capabilities & Services (4) | `HAS_EQUIPMENT`, `PROVIDES`, `ENABLES`, `MITIGATES` | Tracks onboard gear, finds ports providing missing equipment, reduces residual risk |

### 5.3 Core Cypher 5 Logic

- **Seeding and schema constraints:** creates the 4-layer graph and runs all 42 TBox integrity audits (0 blocking errors, 4 documented epistemic gaps).
- **Pre-solver feasibility pruning:** removes incompatible transport modes (`sea_rail`), ports too shallow for the vessel (`ship.draft > port.max_draft`), active bans (Buster Call on Enies Lobby) and corridors requiring unobtainable equipment (Seastone for Calm Belt).
- **Prescriptive 5-hop compliance inference:** finds missing mandatory equipment and the stopovers that provide it (e.g. Bubble Coating at Sabaody, +72 h).

```cypher
MATCH (s:Ship {name: $ship_name})-[:SUBJECT_TO]->(reg:Regulation)-[:REQUIRES]->(eq:Equipment)
WHERE NOT (s)-[:HAS_EQUIPMENT]->(eq)
OPTIONAL MATCH (eq)<-[:ENABLES]-(srv:Service)<-[:PROVIDES]-(p:Port)
RETURN eq.name AS missing_equipment, srv.name AS service, p.name AS provider_port
```

- **Write-back, live shocks and rollback:** persists solved MILP plans into AuraDB (checking 0.0 nm distance drift), applies the 4 shock mutations in Cypher and restores the 40-node / 80-edge baseline.

## 6. Isomorphic Validation Testbed

*Grand Line → Real Cruise Constraints*

Open maritime datasets (AIS tracks, port depth charts, weather grids, IMO regulatory PDFs) are fragmented and rarely combine bathymetry, multi-hop compliance services, active bans, transit fees and calibrated passenger discomfort in one hand-auditable benchmark. The engine is therefore validated on an **isomorphic synthetic testbed** (31 core operational entities) named after the Grand Line.

> **Methodological note (structural realism vs. demonstration magnitudes):** The structure of every rule and trade-off mirrors real passenger-cruise operations. Selected values (72 h technical service, 28 kn upper speed bound, 12,000-unit tank) are calibrated to surface boundary cases (constant-speed infeasibility, slow-steaming comfort paradox). Because all parameters live as Neo4j node properties, recalibrating to empirical cruise figures (12–21 kn, LNG/fuel tonnes, 6–12 h calls) requires zero solver code changes.

### One-to-One Operational Correspondence

| Real Cruise Constraint | Testbed Identifier | Validation Role |
| --- | --- | --- |
| Medium passenger cruise ship (4.5 m draft, 12,000 tank, 10–28 kn) | Thousand Sunny | Reference vessel for multi-objective MILP, single-tank autonomy and comfort |
| Heavy deep-draft specialized vessel (7.2 m, reinforced hull) | Marine Battleship | Draft-based port pruning (Alabasta blocked) and Pareto inversion |
| Incompatible transport mode (coastal rail shuttle) | Puffing Tom (`sea_rail`) | Pre-solver modal pruning of non-maritime edges |
| Certified bridge gear (navigation and low-visibility aids) | Log Pose & Fog Bank | Linked via `HAS_EQUIPMENT` / `MITIGATES` to lower residual risk |
| Shallow-draft origin port (max 6.5 m quay depth) | Alabasta | Vessel-dependent port accessibility |
| Bunkering and maintenance hub (6 h dwell, 15k fee) | Water 7 | Hosts the binary optional refueling decision |
| Mandatory compliance port (+72 h, 50k service, 8 h dwell) | Sabaody (Bubble Coating) | Injected automatically via Cypher inference |
| Strictly regulated destination (55 nm final approach) | Fish-Man Island | Enforces equipment state coupling ($h_{v,q}$) before entry |
| Sheltered calm-sea corridor (910 nm, 1.05x fuel/comfort, risk 0.0) | Paradise Trade-Wind | Eco & Comfort route resolving the slow-steaming paradox |
| Exposed rough/foggy shortcut (840 nm, 1.35x fuel, 1.70x discomfort, R=3.4) | Florian Triangle | Fast corridor exposing the slow-steaming discomfort paradox |
| Extreme hazard zone requiring specialized hull (610 nm, 1.80x fuel) | Calm Belt (Sea Kings) | Pruned by default; unlocked in Shock 4 (hull retrofit) |
| Temporary naval exclusion zone (210 + 540 nm shortcut) | Enies Lobby Waters | Blocked by active ban (Buster Call); reopened in Shock 1 |
| Sovereign transit fee / canal toll (100,000 Berry) | Tenryuubito Tribute Tax | Financial constraint attached via `APPLIES_TO` |

## 7. Exact MILP Formulation (OR-Tools SCIP)

Marine propulsion fuel burn scales non-linearly (cubically) with vessel speed. Binary speed selectors $x_{e,k} \in \{0, 1\}$ over discrete speed levels $v_k \in \{10, \dots, 28\}$ kn linearize the cubic fuel law exactly on the speed grid:

$$F_{e,k} = r_{\text{ref}} \cdot \left(\frac{d_e}{v_{\text{ref}}}\right) \cdot \left(\frac{v_k}{v_{\text{ref}}}\right)^2 \cdot \left[1 + \sum_{z} \rho_{e,z} \cdot \left(\alpha_z^{\text{fuel}} - 1\right)\right]$$

Where:

- $d_e$: distance of leg $e$ (nm)
- $v_{\text{ref}}, r_{\text{ref}}$: reference cruising speed and fuel burn rate
- $\rho_{e,z}$: fraction of leg $e$ crossing weather zone $z$
- $\alpha_z^{\text{fuel}}$: fuel penalty multiplier of weather zone $z$

### Hard Operational Constraints

- **Flow conservation and subtour elimination:** directed network flow conservation with Miller–Tucker–Zemlin (MTZ) constraints.
- **Fuel inventory and optional bunkering:** tank level $q_v \le 12{,}000$ along the route, with a binary refueling option at Water 7.
- **Equipment state coupling:** binary acquisition state $h_{v,q}$ enforcing mandatory equipment (Bubble Coating at Sabaody) before entering the regulated leg to Fish-Man Island.
- **Dwell and service accounting:** port turnaround times (6–8 h) and the mandatory compliance service (72 h).
- **ε-constraint Pareto sweep:** hard time budget $T(x) \le T_{\max}$ swept across feasible budgets to trace the non-dominated frontier.

## 8. Validation Benchmarks & Live Shock Resilience

### 8.1 Reference Voyage (Alabasta → Fish-Man Island, Thousand Sunny)

| Voyage Profile (leg speeds, kn) | Corridor | Distance | Duration | Fuel / CO₂ | Discomfort | Risk |
| --- | --- | --- | --- | --- | --- | --- |
| Fixed 18 kn (no refuel) | Any | 1,515 nm | **Infeasible** | Exceeds 12,000 tank | — | — |
| Sprint + refueling (27/22/23) | Florian | 1,515 nm | 151.5 h | 23,171 | 12.7 h | 3.4 |
| Single-tank optimum (18/17/14) | Florian | 1,515 nm | 173.8 h | 11,971 (99.8%) | 16.6 h | 3.4 |
| Eco & Comfort optimum (10/10/10) | Trade-Wind | 1,585 nm | 244.5 h | 3,942 (-83.0%) | 5.7 h (-79.6%) | 0.0 |

### 8.2 Four Operational Validation Cases

**Case 1: Eco-comfort trade-off and slow-steaming paradox.** Slowing down inside the exposed Florian shortcut increases passenger exposure and worsens discomfort (12.7 h → 28.2 h). Switching to the sheltered Trade-Wind detour (+70 nm) cuts fuel/CO₂ by 83.0%, reduces discomfort by 79.6% (5.7 h) and drops risk to 0.00.

**Case 2: Single-tank autonomy optimization.** A constant 18 kn without bunkering is infeasible. Leg-by-leg speed optimization (18/17/14 kn) restores feasibility in 173.8 h using 11,971 of 12,000 units (99.8%).

**Case 3: Heterogeneous fleet adaptation.** At 18 kn (Water 7 → Fish-Man), Trade-Wind cuts discomfort by 85.4% for +3.89 h. For the Marine Battleship (7.2 m draft, Seastone hull), Alabasta (6.5 m) is pruned and Florian becomes strictly dominated by Calm Belt (fleet-driven Pareto inversion).

**Case 4: Live operational shock resilience.** 4/4 shocks, 0 code edits, 0.0 nm write-back drift and a clean 40/80 rollback.

| Shock | Event | Response |
| --- | --- | --- |
| 1. Ban lifted | Enies Lobby reopened in Neo4j | Saves 4.2 h and 8.0% fuel |
| 2. Typhoon / storm alert | Trade-Wind degraded | Speed modulation (16/16/14 kn, +7.4 h) or rerouting via Florian (+19.6% fuel) |
| 3. Service port outage | Sabaody coating service disabled | Exact `INFEASIBLE` verdict with full regulatory trace; no non-compliant route returned |
| 4. Equipment retrofit | One `HAS_EQUIPMENT` edge added (Seastone) | Calm Belt unlocked, saving 14.4 h |

## 9. Python Graph Generation and Poster Visualizations

The poster's analytical charts are generated reproducibly in Python from the solver and Neo4j outputs.

| Figure | What it shows |
| --- | --- |
| Pareto frontier | Duration vs. fuel/CO₂ with the 12,000-unit threshold, contrasting sprint, single-tank and eco profiles |
| Slow-steaming comfort paradox | Discomfort across speeds: slowing on Florian (28.2 h) vs. rerouting via Trade-Wind (5.7 h) |
| Speed and fuel profile | SCIP speed allocation per leg and cumulative tank usage (99.8%) |
| Live shock impact | Time, fuel and feasibility deltas for the 4 mutations, before and after rollback |
| Knowledge graph and network | 4-layer ontology, pruned vs. feasible corridors and the compliance inference chain |

## 10. Repository Structure and Setup

```text
maritime-dss/
├── .env               # Neo4j AuraDB credentials (excluded from git)
├── .gitignore         # Excludes .env, .venv, __pycache__
├── requirements.txt   # Python dependencies
├── README.md          # Project documentation
├── cypher/            # Seed, 42 TBox audits, pruning, 5-hop, shocks and rollback
├── python/            # Pareto screening, SCIP MILP and poster figure scripts
└── poster/            # Exported figures and final scientific poster
```

### Prerequisites and Installation

- Python 3.10+
- An active Neo4j AuraDB (or local Neo4j 5+) instance

```bash
git clone <your-repository-url>
cd maritime-dss
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install neo4j python-dotenv pandas numpy networkx ortools matplotlib seaborn plotly
```

### Environment Configuration

Create a `.env` file at the project root:

```env
NEO4J_URI=neo4j+s://<your-instance-id>.databases.neo4j.io
NEO4J_USER=neo4j
NEO4J_PASSWORD=<your-password>
NEO4J_DATABASE=neo4j
```

> ⚠️ Never commit `.env`. Add these lines to `.gitignore`:

```gitignore
.env
.venv/
__pycache__/
*.pyc
```

### Reproducing the Pipeline and Poster Figures

1. **Seed and audit:** run the Cypher 5 scripts in `cypher/` to load the 31 core entities and execute the 42 TBox checks.
2. **Prune and optimize:** run the Python pipeline (Cypher extraction → Pareto screening → SCIP MILP and live shocks).
3. **Generate figures:** run the plotting scripts to export the poster charts (PNG/SVG/PDF).

## 11. Deployment Roadmap to Real-World Cruises

Because no testbed rules are hardcoded in Python, migrating to a real Western Mediterranean itinerary (e.g. La Goulette (Tunis) → Palermo → Genoa → Marseille) requires only one-to-one Neo4j data substitution.

| System Layer | Testbed Entity | Real-World Data Feed |
| --- | --- | --- |
| Ports & bathymetry | Alabasta (6.5 m), Water 7 (bunkering), Sabaody | UN/LOCODE and EMODnet berth depths, LNG/bunker terminals, pilotage and turnaround times |
| Regulations & fees | Buster Call Ban, Tenryuubito Tax, Coating Mandate | IMO Med SECA (≤ 0.10% sulfur), Pelagos Sanctuary (REPCET cetacean anti-collision), NAVAREA notices, canal tolls |
| Weather & comfort | Trade-Wind, Florian Fog, Calm Belt, Typhoon shock | Copernicus Marine / NOAA significant wave height, wind/current vectors, visibility and seasickness indices |

## 12. Academic Context

Developed as an Operations Research and Knowledge Graph engineering project at **ESSAI, University of Carthage (Tunisia)**.
