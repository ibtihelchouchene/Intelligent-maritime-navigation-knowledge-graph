apply_schema.py:

import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

# 1. Load AuraDB credentials from .env in the same folder
base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

# 2. Read schema_setup.cypher and split into individual Cypher statements
schema_file = base_dir / "schema_setup.cypher"
if not schema_file.is_file():
    raise FileNotFoundError(f"Could not find {schema_file}. Make sure you saved it!")

raw_text = schema_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

# 3. Execute all statements against Neo4j Aura and verify counts
with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} schema statements from {schema_file.name}...")

    for i, stmt in enumerate(statements, start=1):
        driver.execute_query(stmt)

    # Verify constraints grouped by type
    c_records, _, _ = driver.execute_query(
        "SHOW CONSTRAINTS YIELD name, type RETURN type, count(name) AS count ORDER BY type"
    )
    print("\n--- Active Constraints ---")
    total_constraints = 0
    for row in c_records:
        print(f"  {row['type']}: {row['count']}")
        total_constraints += row["count"]
    print(f"  TOTAL CONSTRAINTS: {total_constraints}")

    # Verify non-lookup indexes
    i_records, _, _ = driver.execute_query(
        "SHOW INDEXES YIELD name, type, state WHERE type <> 'LOOKUP' RETURN state, count(name) AS count"
    )
    print("\n--- Active Indexes (Non-Lookup) ---")
    for row in i_records:
        print(f"  State={row['state']}: {row['count']}")



export_and_writeback.py

import csv
import json
import math
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
from neo4j import GraphDatabase

from optimize_milp import solve_maritime_milp
from optimize_voyage import (
    AUTH,
    URI,
    build_feasible_digraph,
    evaluate_path,
    fetch_network_facts,
    fetch_ship_context,
    tag_pareto_frontier,
)

BASE_DIR = Path(__file__).parent
OUT_DIR = BASE_DIR / "outputs"
OUT_DIR.mkdir(exist_ok=True)


# ==============================================================================
# 1. GENERATE DENSE 15-POINT MILP FRONTIER & FLEET COMPARISON DATA
# ==============================================================================
def collect_milp_frontier(G, ship: dict, origin_id: str, dest_id: str, n_points: int = 15) -> tuple[dict, list[dict]]:
    speeds = [float(v) for v in range(10, int(ship["max_speed"]) + 1)]
    single_tank_sol = solve_maritime_milp(
        G, ship, origin_id, dest_id, speeds=speeds, allow_refuel=False, objective_mode="min_time"
    )
    min_t_sol = solve_maritime_milp(
        G, ship, origin_id, dest_id, speeds=speeds, allow_refuel=True, objective_mode="min_time"
    )
    min_f_sol = solve_maritime_milp(
        G, ship, origin_id, dest_id, speeds=speeds, allow_refuel=True, objective_mode="min_fuel"
    )

    t_lo, t_hi = min_t_sol["total_hours"], min_f_sol["total_hours"]
    deadlines = [
        math.ceil((t_lo + i * (t_hi - t_lo) / (n_points - 1)) * 10) / 10
        for i in range(n_points)
    ]

    frontier = []
    seen = set()
    for dline in deadlines:
        sol = solve_maritime_milp(
            G, ship, origin_id, dest_id, speeds=speeds, allow_refuel=True, objective_mode="min_fuel", max_hours=dline
        )
        if sol:
            key = (sol["total_hours"], sol["total_fuel"], sol["corridor"])
            if key not in seen:
                seen.add(key)
                frontier.append({"deadline_h": dline, **sol})

    return single_tank_sol, frontier


def collect_fleet_comparison(driver, net: dict, origin_id: str, dest_id: str) -> dict:
    fleet_results = {}
    for ship_id in ("SHIP_SUNNY_01", "SHIP_MARINE_01"):
        ship = fetch_ship_context(driver, ship_id)
        G, _ = build_feasible_digraph(ship, net)
        raw_paths = list(nx.all_simple_edge_paths(G, source=origin_id, target=dest_id))
        evaluated = [res for p in raw_paths if (res := evaluate_path(G, ship, p)) is not None]
        evaluated.sort(key=lambda r: r["total_hours"])
        evaluated = tag_pareto_frontier(evaluated)
        fleet_results[ship["name"]] = evaluated
    return fleet_results


# ==============================================================================
# 2. PUBLICATION-READY MATPLOTLIB FIGURES
# ==============================================================================
def plot_milp_frontier(frontier: list[dict], single_tank_sol: dict, tank_cap: float, emission_factor: float) -> Path:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.8), dpi=150)
    fig.suptitle(
        "Thousand Sunny (Alabasta -> Fish-Man Island): Exact MILP Pareto Frontier",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    hours = [r["total_hours"] for r in frontier]
    fuels = [r["total_fuel"] for r in frontier]
    discomf = [r["discomfort"] for r in frontier]

    # --- Panel 1: Time vs. Fuel & Emissions ---
    ax1.plot(hours, fuels, color="#64748b", linestyle="-", linewidth=1.6, zorder=1)
    for r in frontier:
        is_tw = r["corridor"] == "Trade-Wind"
        needs_refuel = r["refuels"] != "None (Single Tank)"
        color = "#10b981" if is_tw else "#ef4444"
        marker = "D" if needs_refuel else "o"
        ax1.scatter(r["total_hours"], r["total_fuel"], c=color, marker=marker, s=75, edgecolors="black", zorder=3)

    # Tank capacity threshold line
    ax1.axhline(tank_cap, color="#f59e0b", linestyle="--", linewidth=1.5, label=f"Tank Capacity ({int(tank_cap)} Cola)")
    ax1.scatter(
        single_tank_sol["total_hours"],
        single_tank_sol["total_fuel"],
        c="#2563eb",
        marker="*",
        s=190,
        edgecolors="black",
        zorder=4,
        label=f"Min-Time Single Tank ({single_tank_sol['total_hours']}h)",
    )

    # Legend proxies
    ax1.scatter([], [], c="#ef4444", marker="D", edgecolors="black", label="Florian (Refuel @ Water 7)")
    ax1.scatter([], [], c="#ef4444", marker="o", edgecolors="black", label="Florian (Single Tank)")
    ax1.scatter([], [], c="#10b981", marker="o", edgecolors="black", label="Trade-Wind (Zero Risk, Single Tank)")

    ax1.set_title("Voyage Time vs. Fuel & Emissions (Cubic Law)", fontsize=11, fontweight="bold")
    ax1.set_xlabel("Total Voyage Time (hours, incl. Sabaody coating)")
    ax1.set_ylabel("Total Fuel Burn (Cola units)")
    ax1.grid(True, linestyle=":", alpha=0.6)
    ax1.legend(loc="upper right", fontsize=8.5, frameon=True)

    # Secondary Y-axis for emissions
    ax1_em = ax1.twinx()
    lo, hi = ax1.get_ylim()
    ax1_em.set_ylim(lo * emission_factor, hi * emission_factor)
    ax1_em.set_ylabel("Total Emissions (kg CO2e eq.)")

    # --- Panel 2: Slow-Steaming Discomfort Paradox & Corridor Switch ---
    ax2.plot(hours, discomf, color="#64748b", linestyle="-", linewidth=1.6, zorder=1)
    for r in frontier:
        is_tw = r["corridor"] == "Trade-Wind"
        color = "#10b981" if is_tw else "#ef4444"
        ax2.scatter(r["total_hours"], r["discomfort"], c=color, s=75, edgecolors="black", zorder=3)

    # Annotate corridor switch drop
    tw_points = [r for r in frontier if r["corridor"] == "Trade-Wind"]
    if tw_points:
        tw = tw_points[0]
        ax2.annotate(
            f"Corridor Switch -> Trade-Wind\nDiscomfort: {tw['discomfort']} | Risk: 0.0",
            xy=(tw["total_hours"], tw["discomfort"]),
            xytext=(tw["total_hours"] - 48, tw["discomfort"] + 5.5),
            arrowprops={"arrowstyle": "->", "color": "#059669", "lw": 1.5},
            fontsize=8.5,
            fontweight="bold",
            bbox={"boxstyle": "round,pad=0.35", "fc": "#ecfdf5", "ec": "#10b981"},
        )

    ax2.set_title("Slow-Steaming Discomfort Paradox & Corridor Switch", fontsize=11, fontweight="bold")
    ax2.set_xlabel("Total Voyage Time (hours)")
    ax2.set_ylabel("Passenger Discomfort Index (weighted hrs)")
    ax2.grid(True, linestyle=":", alpha=0.6)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    out_path = OUT_DIR / "milp_pareto_frontier.png"
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_fleet_comparison(fleet_results: dict) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=150)
    fig.suptitle(
        "KG-Pruned Fleet Comparison (Water 7 -> Fish-Man Island): Vessel-Specific Pareto Inversion",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )

    short_label = lambda c: (
        "Calm Belt" if "Calm Belt" in c else
        "Enies Lobby" if "Enies Lobby" in c else
        "Trade-Wind" if "Trade-Wind" in c else
        "Florian Triangle"
    )

    for ax, (ship_name, routes) in zip(axes, fleet_results.items()):
        for r in routes:
            is_pareto = r["pareto_status"] == "PARETO-OPTIMAL"
            color = "#2563eb" if is_pareto else "#9ca3af"
            marker = "o" if is_pareto else "X"
            size = 110 + r["safety_risk"] * 18
            ax.scatter(
                r["total_hours"], r["total_fuel"], s=size, c=color, marker=marker, edgecolors="black", zorder=3
            )
            tag = f"{short_label(r['corridor'])}\n(Risk {r['safety_risk']})"
            if not is_pareto:
                tag += "\n[DOMINATED]"
            ax.annotate(
                tag,
                xy=(r["total_hours"], r["total_fuel"]),
                xytext=(8, -14 if is_pareto else 10),
                textcoords="offset points",
                fontsize=8.2,
                color="#111827" if is_pareto else "#6b7280",
            )

        ax.scatter([], [], c="#2563eb", marker="o", s=90, edgecolors="black", label="Pareto-Optimal")
        ax.scatter([], [], c="#9ca3af", marker="X", s=90, edgecolors="black", label="Strictly Dominated")
        ax.set_title(f"{ship_name} ({len(routes)} KG-Feasible Corridors)", fontsize=10.5, fontweight="bold")
        ax.set_xlabel("Total Voyage Time (hours)")
        ax.set_ylabel("Weather-Adjusted Fuel Burn")
        ax.margins(x=0.22, y=0.22)
        ax.grid(True, linestyle=":", alpha=0.6)
        ax.legend(loc="best", fontsize=8.5)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out_path = OUT_DIR / "fleet_pareto_comparison.png"
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


# ==============================================================================
# 3. BENCHMARK EXPORTS (CSV & JSON)
# ==============================================================================
def export_benchmarks(frontier: list[dict], fleet_results: dict) -> tuple[Path, Path]:
    csv_path = OUT_DIR / "milp_pareto_benchmark.csv"
    fieldnames = [
        "deadline_h", "total_hours", "sail_hours", "total_fuel", "emissions",
        "discomfort", "risk", "berries", "corridor", "refuels", "services", "speeds",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in frontier:
            writer.writerow({k: r[k] for k in fieldnames})

    json_path = OUT_DIR / "voyage_benchmarks.json"
    payload = {
        "provenance": "derived_from_neo4j_auradb_and_ortools_milp",
        "milp_frontier_sunny_ala_fmi": [
            {k: v for k, v in r.items() if k != "leg_plan"} for r in frontier
        ],
        "fleet_comparison_w7_fmi": fleet_results,
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return csv_path, json_path


# ==============================================================================
# 4. CLOSED-LOOP KNOWLEDGE GRAPH WRITE-BACK (IDEMPOTENT MERGE)
# ==============================================================================
def write_derived_route_to_neo4j(
    driver,
    net: dict,
    route_id: str,
    route_name: str,
    ship_id: str,
    origin_id: str,
    dest_id: str,
    sol: dict,
) -> dict:
    leg_lookup = {d["name"]: (lid, d["distance"]) for lid, d in net["legs"].items()}
    ordered_legs = []
    total_distance = 0.0
    for seq, (lname, spd) in enumerate(sol["leg_plan"], start=1):
        lid, dist = leg_lookup[lname]
        total_distance += dist
        ordered_legs.append({"leg_id": lid, "seq": seq, "speed_kn": float(spd)})

    # Idempotent upsert obeying all 42 schema constraints and Step 12 V1b/V2/V6 rules
    driver.execute_query(
        """
        MERGE (rt:Route {route_id: $route_id})
        SET rt.name = $route_name,
            rt.route_type = "milp_optimized",
            rt.allowed_navigation_modes = ["open_ocean", "submersible_coated"],
            rt.total_distance = $total_distance,
            rt.estimated_duration_hours = $total_hours,
            rt.estimated_fuel = $total_fuel,
            rt.estimated_emissions = $emissions,
            rt.estimated_berries = $berries,
            rt.safety_risk_score = $risk,
            rt.target_ship_id = $ship_id,
            rt.status = "recommended",
            rt.data_origin = "derived"
        WITH rt
        OPTIONAL MATCH (rt)-[old:DEPARTS_FROM|ARRIVES_AT|CONTAINS_LEG]->()
        DELETE old
        WITH rt
        MATCH (orig:Port {port_id: $origin_id})
        MATCH (dest:Port {port_id: $dest_id})
        MERGE (rt)-[:DEPARTS_FROM]->(orig)
        MERGE (rt)-[:ARRIVES_AT]->(dest)
        WITH rt
        UNWIND $legs AS item
        MATCH (l:Leg {leg_id: item.leg_id})
        MERGE (rt)-[cl:CONTAINS_LEG]->(l)
        SET cl.sequence_order = item.seq,
            cl.recommended_speed_kn = item.speed_kn
        """,
        route_id=route_id,
        route_name=route_name,
        total_distance=float(round(total_distance, 2)),
        total_hours=float(sol["total_hours"]),
        total_fuel=float(sol["total_fuel"]),
        emissions=float(sol["emissions"]),
        berries=float(sol["berries"]),
        risk=float(sol["risk"]),
        ship_id=ship_id,
        origin_id=origin_id,
        dest_id=dest_id,
        legs=ordered_legs,
    )
    return {"route_id": route_id, "total_distance": round(total_distance, 2), "legs": len(ordered_legs)}


if __name__ == "__main__":
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        driver.verify_connectivity()
        net = fetch_network_facts(driver)
        sunny = fetch_ship_context(driver, "SHIP_SUNNY_01")
        G_sunny, _ = build_feasible_digraph(sunny, net)

        print("1. Computing 15-point MILP Pareto frontier & fleet comparison...")
        single_tank_sol, frontier = collect_milp_frontier(
            G_sunny, sunny, "PORT_ALABASTA_01", "PORT_FISHMAN_01", n_points=15
        )
        fleet_results = collect_fleet_comparison(driver, net, "PORT_WATER7_01", "PORT_FISHMAN_01")

        print("2. Generating publication-ready matplotlib figures & CSV/JSON exports...")
        p1 = plot_milp_frontier(frontier, single_tank_sol, sunny["fuel_capacity"], sunny["emission_factor"])
        p2 = plot_fleet_comparison(fleet_results)
        c_path, j_path = export_benchmarks(frontier, fleet_results)

        print("3. Writing 2 flagship MILP routes back into Neo4j AuraDB (data_origin='derived')...")
        eco_sol = frontier[-1]
        r1 = write_derived_route_to_neo4j(
            driver, net,
            route_id="RTE_MILP_SUNNY_SINGLE_TANK",
            route_name="MILP Optimal: Alabasta to Fish-Man Island (Min-Time Single Tank)",
            ship_id="SHIP_SUNNY_01",
            origin_id="PORT_ALABASTA_01",
            dest_id="PORT_FISHMAN_01",
            sol=single_tank_sol,
        )
        r2 = write_derived_route_to_neo4j(
            driver, net,
            route_id="RTE_MILP_SUNNY_ECO_COMFORT",
            route_name="MILP Optimal: Alabasta to Fish-Man Island (Eco / Zero-Risk Trade-Wind)",
            ship_id="SHIP_SUNNY_01",
            origin_id="PORT_ALABASTA_01",
            dest_id="PORT_FISHMAN_01",
            sol=eco_sol,
        )

        # Verify updated AuraDB totals
        n_count = driver.execute_query("MATCH (n) RETURN count(n) AS c").records[0]["c"]
        r_count = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS c").records[0]["c"]

    print("\n" + "=" * 95)
    print("STEP 16 COMPLETE: VISUAL ANALYTICS, EXPORTS & CLOSED-LOOP KG WRITE-BACK")
    print("=" * 95)
    print(f"  Figure 1 (MILP Frontier)   : {p1.name} ({len(frontier)} distinct Pareto points)")
    print(f"  Figure 2 (Fleet Inversion) : {p2.name}")
    print(f"  Benchmark Exports          : {c_path.name}, {j_path.name}")
    print(f"  Written Route 1            : {r1['route_id']} ({r1['total_distance']} nm, {r1['legs']} legs)")
    print(f"  Written Route 2            : {r2['route_id']} ({r2['total_distance']} nm, {r2['legs']} legs)")
    print(f"  Updated AuraDB Totals      : {n_count} Nodes (Expected: 40) | {r_count} Relationships (Expected: 80)")





expand_or_network.cypher


/ ==============================================================================
// PHASE 4 - STEP 13: MULTI-OBJECTIVE ROUTING NETWORK EXPANSION
// Adds 7 Nodes (1 Port, 1 WeatherZone, 1 Hazard, 4 Legs) & 15 Relationships
// ==============================================================================

// ------------------------------------------------------------------------------
// 1. NEW NODES (7)
// ------------------------------------------------------------------------------
// Port: Enies Lobby (closes V1a dangling Sea Train leg & enables judicial corridor)
MERGE (p:Port {port_id: "PORT_ENIES_01"})
SET p.name = "Enies Lobby",
    p.region = "Paradise",
    p.latitude = 15.10,
    p.longitude = 115.60,
    p.max_draft = 14.0,
    p.docking_fee = 10000.0,
    p.port_capacity = 20,
    p.min_turnaround_hours = 5.0,
    p.operating_window = "00:00-24:00",
    p.data_origin = "mixed";

// WeatherZone: Calm southern trade-wind corridor (enables comfort/fuel Pareto trade-off)
MERGE (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
SET z.name = "Paradise Trade-Wind Corridor",
    z.region = "Paradise",
    z.wave_height = 0.8,
    z.wind_speed = 14.0,
    z.visibility = 10.0,
    z.sea_current_speed = 1.5,
    z.sea_current_direction = "E",
    z.navigation_difficulty = 2,
    z.fuel_penalty_factor = 1.05,
    z.comfort_penalty_factor = 1.05,
    z.data_origin = "simulated";

// NavigationHazard: Tarai Current Whirlpools for Enies Lobby Waters
MERGE (h:NavigationHazard {hazard_id: "HAZ_WHIRLPOOL_01"})
SET h.name = "Tarai Current Whirlpools",
    h.hazard_type = "hydrodynamic",
    h.base_risk_score = 8,
    h.description = "High-velocity vortex currents surrounding the Judicial Island gates.",
    h.data_origin = "mixed";

// Competing Open-Ocean Legs (4)
MERGE (l1:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
SET l1.name = "Water 7 -> Enies Lobby (Open Ocean)",
    l1.distance = 210.0,
    l1.base_travel_hours = 14.0,
    l1.required_navigation_mode = "open_ocean",
    l1.min_depth = 18.0,
    l1.data_origin = "simulated";

MERGE (l2:Leg {leg_id: "LEG_EL_SAB_01"})
SET l2.name = "Enies Lobby -> Sabaody Archipelago",
    l2.distance = 540.0,
    l2.base_travel_hours = 36.0,
    l2.required_navigation_mode = "open_ocean",
    l2.min_depth = 20.0,
    l2.data_origin = "simulated";

MERGE (l3:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
SET l3.name = "Water 7 -> Sabaody (Trade-Wind Detour)",
    l3.distance = 910.0,
    l3.base_travel_hours = 60.7,
    l3.required_navigation_mode = "open_ocean",
    l3.min_depth = 25.0,
    l3.data_origin = "simulated";

MERGE (l4:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
SET l4.name = "Water 7 -> Sabaody (Calm Belt Express)",
    l4.distance = 610.0,
    l4.base_travel_hours = 40.7,
    l4.required_navigation_mode = "open_ocean",
    l4.min_depth = 30.0,
    l4.data_origin = "simulated";

// ------------------------------------------------------------------------------
// 2. GAP-CLOSING RELATIONSHIPS (3)
// ------------------------------------------------------------------------------
// Close V1a: Connect Puffing Tom Sea Rail leg to Enies Lobby
MATCH (l:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
MATCH (p:Port {port_id: "PORT_ENIES_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

// Link Tarai Current Whirlpools to Enies Lobby Waters
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_WHIRLPOOL_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "High",
    r.risk_multiplier = 1.9;

// Map Alabasta -> Water 7 leg to the calm Paradise Trade-Wind Corridor
MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.60;

// ------------------------------------------------------------------------------
// 3. COMPETING CORRIDOR RELATIONSHIPS (12)
// ------------------------------------------------------------------------------
// Leg A1: Water 7 -> Enies Lobby (Open Ocean)
MATCH (l:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
MATCH (p:Port {port_id: "PORT_ENIES_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.50;

// Leg A2: Enies Lobby -> Sabaody Archipelago
MATCH (l:Leg {leg_id: "LEG_EL_SAB_01"})
MATCH (p:Port {port_id: "PORT_ENIES_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_EL_SAB_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_EL_SAB_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.30;

// Leg B: Water 7 -> Sabaody (Trade-Wind Detour)
MATCH (l:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.85;

// Leg C: Water 7 -> Sabaody (Calm Belt Express)
MATCH (l:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.70;







optimize_milp.py :
from neo4j import GraphDatabase
from ortools.linear_solver import pywraplp

from optimize_voyage import (
    AUTH,
    MITIGATION_FACTOR,
    URI,
    build_feasible_digraph,
    fetch_network_facts,
    fetch_ship_context,
)

# Explicit solver-level simulation assumptions for port bunkering
REFUEL_FIXED_HOURS = 2.0
FUEL_UNIT_PRICE_BERRIES = 2.5


def solve_maritime_milp(
    G,
    ship: dict,
    origin_id: str,
    dest_id: str,
    speeds: list[float],
    allow_refuel: bool = True,
    objective_mode: str = "min_fuel",
    max_hours: float | None = None,
) -> dict | None:
    solver = pywraplp.Solver.CreateSolver("SCIP") or pywraplp.Solver.CreateSolver("CBC")
    if solver is None:
        raise RuntimeError("No MILP solver backend (SCIP/CBC) available in OR-Tools.")

    ports = list(G.nodes())
    port_idx = {p: i for i, p in enumerate(ports)}
    n_ports = len(ports)

    # Index parallel legs cleanly by unique leg_id (MultiDiGraph key)
    edge_meta = {}
    out_edges = {p: [] for p in ports}
    in_edges = {p: [] for p in ports}

    v_ref = ship["cruising_speed"]
    r_ref = ship["fuel_consumption_rate"]
    q_max = ship["fuel_capacity"]

    for u, v, lid, data in G.edges(keys=True, data=True):
        fuel_mult = 1.0
        comfort_mult = 1.0
        leg_risk = 0.0
        for z in data["zones"]:
            exp = z["exposure_ratio"]
            fuel_mult += exp * (z["fuel_pen"] - 1.0)
            comfort_mult += exp * (z["comfort_pen"] - 1.0)
            for h in z["hazards"]:
                mit_lvl = ship["mitigations"].get(h["hazard_id"], "None")
                leg_risk += exp * h["base_risk"] * h["risk_mult"] * MITIGATION_FACTOR[mit_lvl]

        # Precompute exact cubic-law fuel, time, and discomfort for each discrete speed
        speed_stats = {}
        for spd in speeds:
            hrs = data["distance"] / spd
            fuel = r_ref * (data["distance"] / v_ref) * ((spd / v_ref) ** 2) * fuel_mult
            # A single leg cannot consume more than full tank capacity
            if fuel <= q_max:
                speed_stats[spd] = {
                    "hours": hrs,
                    "fuel": fuel,
                    "discomfort": hrs * (comfort_mult - 1.0),
                }

        if speed_stats:
            edge_meta[lid] = {
                "u": u,
                "v": v,
                "data": data,
                "risk": leg_risk,
                "speed_stats": speed_stats,
            }
            out_edges[u].append(lid)
            in_edges[v].append(lid)

    # Identify all equipment items required anywhere in the pruned graph
    req_eqs = set()
    edge_req_eq = {}
    for lid, em in edge_meta.items():
        reqs = set()
        if em["data"]["required_mode"] == "submersible_coated":
            reqs.add("EQ_COATING_01")
        for reg in G.nodes[em["v"]]["regulations"]:
            if reg["regulation_type"] == "equipment_mandate" and reg["is_hard"]:
                if not ship["exemptions"].get(reg["regulation_id"], False):
                    reqs.add(reg["required_eq_id"])
        edge_req_eq[lid] = reqs
        req_eqs.update(reqs)

    # --------------------------------------------------------------------------
    # DECISION VARIABLES
    # --------------------------------------------------------------------------
    # x[lid, spd] = 1 if leg lid is traversed at speed spd
    x = {
        (lid, spd): solver.BoolVar(f"x_{lid}_{spd}")
        for lid, em in edge_meta.items()
        for spd in em["speed_stats"]
    }
    x_edge = {
        lid: solver.Sum(x[lid, spd] for spd in em["speed_stats"])
        for lid, em in edge_meta.items()
    }

    # y[p] = 1 if port p is visited
    y = {p: solver.BoolVar(f"y_{p}") for p in ports}

    # Fuel state: arrival fuel q_arr[p], bunkered fuel b[p], refuel binary z_ref[p]
    q_arr = {p: solver.NumVar(0.0, q_max, f"q_{p}") for p in ports}
    b = {
        p: solver.NumVar(
            0.0,
            q_max if (allow_refuel and p not in (origin_id, dest_id)) else 0.0,
            f"b_{p}",
        )
        for p in ports
    }
    z_ref = {p: solver.BoolVar(f"zref_{p}") for p in ports}

    # Equipment state: a[p, eq] (acquired at p), h[p, eq] (held upon departing p)
    a = {}
    h = {}
    for p in ports:
        for eq in req_eqs:
            can_buy = eq in G.nodes[p]["enables"]
            a[p, eq] = solver.BoolVar(f"a_{p}_{eq}") if can_buy else solver.IntVar(0, 0, f"a0_{p}_{eq}")
            h[p, eq] = solver.BoolVar(f"h_{p}_{eq}")

    # MTZ ordering variables for cycle-free paths
    mtz = {p: solver.NumVar(0.0, float(n_ports - 1), f"mtz_{p}") for p in ports}

    # --------------------------------------------------------------------------
    # CONSTRAINTS
    # --------------------------------------------------------------------------
    # 1. Flow conservation & port visits
    for p in ports:
        flow_out = solver.Sum(x_edge[lid] for lid in out_edges[p])
        flow_in = solver.Sum(x_edge[lid] for lid in in_edges[p])
        if p == origin_id:
            solver.Add(flow_out - flow_in == 1)
            solver.Add(y[p] == 1)
            solver.Add(mtz[p] == 0)
        elif p == dest_id:
            solver.Add(flow_out - flow_in == -1)
            solver.Add(y[p] == flow_in)
        else:
            solver.Add(flow_out - flow_in == 0)
            solver.Add(y[p] == flow_in)

    # At most one speed chosen per leg
    for lid in edge_meta:
        solver.Add(x_edge[lid] <= 1)

    # MTZ subtour elimination
    for lid, em in edge_meta.items():
        u, v = em["u"], em["v"]
        if v != origin_id:
            solver.Add(mtz[v] >= mtz[u] + 1 - n_ports * (1 - x_edge[lid]))

    # 2. Fuel inventory & bunkering balance
    solver.Add(q_arr[origin_id] == q_max)
    for p in ports:
        solver.Add(q_arr[p] + b[p] <= q_max)
        solver.Add(b[p] <= q_max * z_ref[p])
        solver.Add(z_ref[p] <= y[p])
        if not allow_refuel or p in (origin_id, dest_id):
            solver.Add(z_ref[p] == 0)

    for lid, em in edge_meta.items():
        u, v = em["u"], em["v"]
        leg_fuel_expr = solver.Sum(
            em["speed_stats"][spd]["fuel"] * x[lid, spd] for spd in em["speed_stats"]
        )
        big_m = q_max + max(s["fuel"] for s in em["speed_stats"].values())
        solver.Add(q_arr[v] <= q_arr[u] + b[u] - leg_fuel_expr + big_m * (1 - x_edge[lid]))
        solver.Add(q_arr[v] >= q_arr[u] + b[u] - leg_fuel_expr - big_m * (1 - x_edge[lid]))

    # 3. Symbolic equipment tracking & hard mandates
    for eq in req_eqs:
        if eq in ship["equipment"]:
            solver.Add(h[origin_id, eq] == 1)
            solver.Add(a[origin_id, eq] == 0)
        else:
            solver.Add(h[origin_id, eq] == a[origin_id, eq])

        for p in ports:
            solver.Add(a[p, eq] <= y[p])
            solver.Add(h[p, eq] <= y[p])

        for lid, em in edge_meta.items():
            u, v = em["u"], em["v"]
            if v != origin_id:
                solver.Add(h[v, eq] <= h[u, eq] + a[v, eq] + (1 - x_edge[lid]))
            if eq in edge_req_eq[lid]:
                solver.Add(x_edge[lid] <= h[u, eq])

    # --------------------------------------------------------------------------
    # OBJECTIVE EXPRESSIONS
    # --------------------------------------------------------------------------
    sail_hours_expr = solver.Sum(
        em["speed_stats"][spd]["hours"] * x[lid, spd]
        for lid, em in edge_meta.items()
        for spd in em["speed_stats"]
    )
    turnaround_expr = solver.Sum(
        G.nodes[p]["turnaround_hours"] * y[p] for p in ports if p not in (origin_id, dest_id)
    )
    service_hours_expr = solver.Sum(
        G.nodes[p]["enables"][eq]["duration_hours"] * a[p, eq]
        for p in ports
        for eq in req_eqs
        if eq in G.nodes[p]["enables"]
    )
    refuel_hours_expr = solver.Sum(REFUEL_FIXED_HOURS * z_ref[p] for p in ports)
    total_hours_expr = sail_hours_expr + turnaround_expr + service_hours_expr + refuel_hours_expr

    total_fuel_expr = solver.Sum(
        em["speed_stats"][spd]["fuel"] * x[lid, spd]
        for lid, em in edge_meta.items()
        for spd in em["speed_stats"]
    )
    total_discomfort_expr = solver.Sum(
        em["speed_stats"][spd]["discomfort"] * x[lid, spd]
        for lid, em in edge_meta.items()
        for spd in em["speed_stats"]
    )
    total_risk_expr = solver.Sum(em["risk"] * x_edge[lid] for lid, em in edge_meta.items())

    port_fees_expr = solver.Sum(
        (
            G.nodes[p]["docking_fee"]
            + sum(
                reg["penalty_cost"]
                for reg in G.nodes[p]["regulations"]
                if reg["regulation_type"] == "fiscal_tariff"
                and not ship["exemptions"].get(reg["regulation_id"], False)
            )
        )
        * y[p]
        for p in ports
        if p != origin_id
    )
    service_fees_expr = solver.Sum(
        G.nodes[p]["enables"][eq]["service_fee"] * a[p, eq]
        for p in ports
        for eq in req_eqs
        if eq in G.nodes[p]["enables"]
    )
    bunker_cost_expr = solver.Sum(FUEL_UNIT_PRICE_BERRIES * b[p] for p in ports)
    total_berries_expr = port_fees_expr + service_fees_expr + bunker_cost_expr

    if max_hours is not None:
        solver.Add(total_hours_expr <= max_hours + 1e-6)

    # Lexicographic tie-breakers prevent weakly dominated solutions
    if objective_mode == "min_time":
        solver.Minimize(total_hours_expr + 1e-5 * total_fuel_expr + 1e-7 * total_berries_expr)
    elif objective_mode == "min_fuel":
        solver.Minimize(total_fuel_expr + 1e-3 * total_hours_expr + 1e-6 * total_berries_expr)
    else:
        raise ValueError(f"Unsupported objective_mode: {objective_mode}")

    status = solver.Solve()
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        return None

    # Reconstruct ordered path from origin to destination
    chosen_by_u = {}
    for lid, em in edge_meta.items():
        for spd in em["speed_stats"]:
            if x[lid, spd].solution_value() > 0.5:
                chosen_by_u[em["u"]] = (lid, em["v"], spd, em["data"]["name"])

    leg_plan = []
    cur = origin_id
    while cur != dest_id:
        lid, nxt, spd, lname = chosen_by_u[cur]
        leg_plan.append((lname, spd))
        cur = nxt

    refuels = [
        f"{G.nodes[p]['name']}(+{b[p].solution_value():.0f})"
        for p in ports
        if b[p].solution_value() > 1e-3
    ]
    services = [
        f"{G.nodes[p]['enables'][eq]['service_name']}@{G.nodes[p]['name']}"
        for p in ports
        for eq in req_eqs
        if eq in G.nodes[p]["enables"] and a[p, eq].solution_value() > 0.5
    ]

    tot_fuel = total_fuel_expr.solution_value()
    corridor_tag = "Trade-Wind" if any("Trade-Wind" in name for name, _ in leg_plan) else "Florian"

    return {
        "corridor": corridor_tag,
        "total_hours": round(total_hours_expr.solution_value(), 2),
        "sail_hours": round(sail_hours_expr.solution_value(), 2),
        "total_fuel": round(tot_fuel, 2),
        "emissions": round(tot_fuel * ship["emission_factor"], 1),
        "discomfort": round(total_discomfort_expr.solution_value(), 2),
        "risk": round(total_risk_expr.solution_value(), 2),
        "berries": round(total_berries_expr.solution_value(), 1),
        "refuels": ", ".join(refuels) if refuels else "None (Single Tank)",
        "services": ", ".join(services) if services else "None",
        "speeds": " / ".join(f"{int(spd)}kn" for _, spd in leg_plan),
        "leg_plan": leg_plan,
    }


def print_table(cols: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(c), *(len(r[i]) for r in rows)) for i, c in enumerate(cols)]
    print("  " + " | ".join(c.ljust(widths[i]) for i, c in enumerate(cols)))
    print("  " + "-+-".join("-" * w for w in widths))
    for r in rows:
        print("  " + " | ".join(r[i].ljust(widths[i]) for i, _ in enumerate(cols)))


if __name__ == "__main__":
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        driver.verify_connectivity()
        net = fetch_network_facts(driver)
        ship = fetch_ship_context(driver, "SHIP_SUNNY_01")
        G, _ = build_feasible_digraph(ship, net)

    origin, dest = "PORT_ALABASTA_01", "PORT_FISHMAN_01"
    speed_grid = [float(v) for v in range(10, int(ship["max_speed"]) + 1)]

    print("=" * 118)
    print(f"MILP VARIABLE-SPEED & BUNKERING BENCHMARK: {ship['name']} | Alabasta -> Fish-Man Island (Tank: {ship['fuel_capacity']} Cola)")
    print("=" * 118)

    # Experiment 1: Fixed 18.0 kn cruising speed without refueling
    res_fixed = solve_maritime_milp(G, ship, origin, dest, speeds=[18.0], allow_refuel=False, objective_mode="min_time")
    print("\n[Experiment 1] Fixed Cruising Speed (18.0 kn), No Refueling:")
    print(f"  Result -> {'INFEASIBLE (exceeds 12,000 Cola tank capacity)' if res_fixed is None else res_fixed}")

    # Experiment 2: Variable-speed slow steaming without refueling
    res_single = solve_maritime_milp(G, ship, origin, dest, speeds=speed_grid, allow_refuel=False, objective_mode="min_time")
    print("\n[Experiment 2] Single-Tank Slow Steaming (10-28 kn, No Refueling, Min-Time):")
    if res_single:
        print(f"  Status   -> FEASIBLE on single tank! Corridor: {res_single['corridor']} | Services: {res_single['services']}")
        print(f"  Metrics  -> Time: {res_single['total_hours']}h (Sail {res_single['sail_hours']}h) | Fuel: {res_single['total_fuel']} / {ship['fuel_capacity']} | Emissions: {res_single['emissions']} | Risk: {res_single['risk']}")
        print("  Leg Speeds:")
        for lname, spd in res_single["leg_plan"]:
            print(f"    - {lname:<42}: {int(spd)} kn")

    # Experiment 3: Epsilon-Constraint Pareto Frontier (Variable Speed + Optional Bunkering)
    print("\n[Experiment 3] Epsilon-Constraint Pareto Frontier (Variable Speed 10-28 kn + Optional Refueling):")
    min_time_sol = solve_maritime_milp(G, ship, origin, dest, speeds=speed_grid, allow_refuel=True, objective_mode="min_time")
    min_fuel_sol = solve_maritime_milp(G, ship, origin, dest, speeds=speed_grid, allow_refuel=True, objective_mode="min_fuel")
    import math
    t_lo = min_time_sol["total_hours"]
    t_hi = min_fuel_sol["total_hours"]
    deadlines = [math.ceil((t_lo + i * (t_hi - t_lo) / 7) * 10) / 10 for i in range(8)]

    cols = ["Deadline", "Hours", "Fuel", "Emissions", "Discomf", "Risk", "Berries", "Corridor", "Refuel", "Leg Speeds (Ala->W7 / W7->Sab / Sab->FMI)"]
    rows = []
    for dline in deadlines:
        sol = solve_maritime_milp(G, ship, origin, dest, speeds=speed_grid, allow_refuel=True, objective_mode="min_fuel", max_hours=dline)
        if sol:
            rows.append([
                f"<= {dline}h",
                str(sol["total_hours"]),
                str(sol["total_fuel"]),
                str(sol["emissions"]),
                str(sol["discomfort"]),
                str(sol["risk"]),
                str(sol["berries"]),
                sol["corridor"],
                sol["refuels"],
                sol["speeds"],
            ])
    print_table(cols, rows)




optimize_voyage.py :


import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase
import networkx as nx

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

MITIGATION_FACTOR = {"High": 0.2, "Partial": 0.6, "None": 1.0}
OBJECTIVES = ("total_hours", "total_fuel", "discomfort_idx", "safety_risk", "total_berries")

STAKEHOLDER_PROFILES = {
    "Speed-First Captain": {"total_hours": 0.60, "total_fuel": 0.15, "discomfort_idx": 0.05, "safety_risk": 0.10, "total_berries": 0.10},
    "Eco / Low-Emission Operator": {"total_hours": 0.10, "total_fuel": 0.60, "discomfort_idx": 0.10, "safety_risk": 0.10, "total_berries": 0.10},
    "Luxury Safety & Comfort Cruise": {"total_hours": 0.10, "total_fuel": 0.10, "discomfort_idx": 0.40, "safety_risk": 0.35, "total_berries": 0.05},
}


# ==============================================================================
# STAGE 1: KNOWLEDGE GRAPH EXTRACTION LAYER
# ==============================================================================
def fetch_ship_context(driver, ship_id: str) -> dict:
    ship = driver.execute_query(
        """
        MATCH (s:Ship {ship_id: $ship_id})
        RETURN s.ship_id AS ship_id, s.name AS name, s.ship_type AS ship_type,
               s.navigation_mode AS navigation_mode, s.draft AS draft,
               s.max_speed AS max_speed, s.cruising_speed AS cruising_speed,
               s.fuel_capacity AS fuel_capacity,
               s.fuel_consumption_rate AS fuel_consumption_rate,
               s.emission_factor AS emission_factor
        """,
        ship_id=ship_id,
    ).records[0].data()

    equip_rows = driver.execute_query(
        """
        MATCH (s:Ship {ship_id: $ship_id})-[:HAS_EQUIPMENT {operational_status: "active"}]->(eq:Equipment)
        OPTIONAL MATCH (eq)-[m:MITIGATES]->(h:NavigationHazard)
        RETURN eq.equipment_id AS equipment_id, h.hazard_id AS hazard_id, m.mitigation_level AS level
        """,
        ship_id=ship_id,
    ).records

    ship["equipment"] = {r["equipment_id"] for r in equip_rows}
    ship["mitigations"] = {
        r["hazard_id"]: r["level"] for r in equip_rows if r["hazard_id"] is not None
    }

    reg_rows = driver.execute_query(
        """
        MATCH (s:Ship {ship_id: $ship_id})-[sub:SUBJECT_TO]->(reg:Regulation)
        RETURN reg.regulation_id AS regulation_id, sub.exemption_status AS exempt
        """,
        ship_id=ship_id,
    ).records
    ship["exemptions"] = {r["regulation_id"]: bool(r["exempt"]) for r in reg_rows}
    return ship


def fetch_network_facts(driver) -> dict:
    # 1. Ports + Services + Port Regulations
    ports = {}
    for r in driver.execute_query(
        """
        MATCH (p:Port)
        RETURN p.port_id AS port_id, p.name AS name, p.max_draft AS max_draft,
               p.docking_fee AS docking_fee, p.min_turnaround_hours AS turnaround_hours
        """
    ).records:
        ports[r["port_id"]] = {**r.data(), "enables": {}, "regulations": []}

    for r in driver.execute_query(
        """
        MATCH (p:Port)-[prov:PROVIDES {is_available: true}]->(srv:Service)-[:ENABLES]->(eq:Equipment)
        RETURN p.port_id AS port_id, eq.equipment_id AS eq_id, srv.name AS service_name,
               prov.service_fee AS service_fee, prov.duration_hours AS duration_hours
        """
    ).records:
        ports[r["port_id"]]["enables"][r["eq_id"]] = r.data()

    for r in driver.execute_query(
        """
        MATCH (reg:Regulation)-[:APPLIES_TO]->(p:Port)
        OPTIONAL MATCH (reg)-[:REQUIRES]->(eq:Equipment)
        RETURN p.port_id AS port_id, reg.regulation_id AS regulation_id, reg.name AS name,
               reg.regulation_type AS regulation_type, reg.is_hard_constraint AS is_hard,
               reg.penalty_cost AS penalty_cost, reg.banned_ship_types AS banned_types,
               eq.equipment_id AS required_eq_id, eq.name AS required_eq_name
        """
    ).records:
        ports[r["port_id"]]["regulations"].append(r.data())

    # Equipment obtainable anywhere in the port network
    obtainable_eq = {eq_id for p in ports.values() for eq_id in p["enables"]}

    # 2. Legs + Weather Zones + Hazards + Zone Regulations
    legs = {}
    for r in driver.execute_query(
        """
        MATCH (l:Leg)-[:DEPARTS_FROM]->(orig:Port)
        MATCH (l)-[:ARRIVES_AT]->(dest:Port)
        RETURN l.leg_id AS leg_id, l.name AS name, orig.port_id AS orig_id, dest.port_id AS dest_id,
               l.distance AS distance, l.required_navigation_mode AS required_mode
        """
    ).records:
        legs[r["leg_id"]] = {**r.data(), "zones": []}

    for r in driver.execute_query(
        """
        MATCH (l:Leg)-[cr:CROSSES]->(z:WeatherZone)
        RETURN l.leg_id AS leg_id, z.zone_id AS zone_id, z.name AS zone_name,
               cr.exposure_ratio AS exposure_ratio,
               z.fuel_penalty_factor AS fuel_pen, z.comfort_penalty_factor AS comfort_pen
        """
    ).records:
        if r["leg_id"] in legs:
            legs[r["leg_id"]]["zones"].append({**r.data(), "hazards": [], "regulations": []})

    zone_hazards = {}
    for r in driver.execute_query(
        """
        MATCH (z:WeatherZone)-[hh:HAS_HAZARD]->(h:NavigationHazard)
        RETURN z.zone_id AS zone_id, h.hazard_id AS hazard_id, h.name AS hazard_name,
               h.base_risk_score AS base_risk, hh.risk_multiplier AS risk_mult
        """
    ).records:
        zone_hazards.setdefault(r["zone_id"], []).append(r.data())

    zone_regs = {}
    for r in driver.execute_query(
        """
        MATCH (reg:Regulation)-[:APPLIES_TO]->(z:WeatherZone)
        OPTIONAL MATCH (reg)-[:REQUIRES]->(eq:Equipment)
        RETURN z.zone_id AS zone_id, reg.regulation_id AS regulation_id, reg.name AS name,
               reg.regulation_type AS regulation_type, reg.is_hard_constraint AS is_hard,
               reg.penalty_cost AS penalty_cost, reg.banned_ship_types AS banned_types,
               eq.equipment_id AS required_eq_id, eq.name AS required_eq_name
        """
    ).records:
        zone_regs.setdefault(r["zone_id"], []).append(r.data())

    for leg in legs.values():
        for z in leg["zones"]:
            z["hazards"] = zone_hazards.get(z["zone_id"], [])
            z["regulations"] = zone_regs.get(z["zone_id"], [])

    return {"ports": ports, "legs": legs, "obtainable_eq": obtainable_eq}


# ==============================================================================
# STAGE 2: KG-DRIVEN FEASIBILITY PRUNING (EXPLAINABLE PRE-SOLVER)
# ==============================================================================
def build_feasible_digraph(ship: dict, net: dict) -> tuple[nx.MultiDiGraph, list[str]]:
    G = nx.MultiDiGraph()
    pruning_log = []

    # 1. Prune ports by physical draft
    feasible_ports = set()
    for pid, p in net["ports"].items():
        if ship["draft"] > p["max_draft"]:
            pruning_log.append(
                f"PORT PRUNED [{p['name']}]: ship draft {ship['draft']}m > max_draft {p['max_draft']}m"
            )
        else:
            feasible_ports.add(pid)
            G.add_node(pid, **p)

    # 2. Prune legs by endpoint draft, navigation mode, bans, and unobtainable mandates
    for lid, leg in net["legs"].items():
        if leg["orig_id"] not in feasible_ports or leg["dest_id"] not in feasible_ports:
            pruning_log.append(f"LEG PRUNED [{leg['name']}]: endpoint port blocked by draft")
            continue

        mode_ok = (ship["navigation_mode"] == leg["required_mode"]) or (
            ship["navigation_mode"] == "open_ocean" and leg["required_mode"] == "submersible_coated"
        )
        if not mode_ok:
            pruning_log.append(
                f"LEG PRUNED [{leg['name']}]: ship mode '{ship['navigation_mode']}' != required '{leg['required_mode']}'"
            )
            continue

        blocked_reason = None
        for z in leg["zones"]:
            for reg in z["regulations"]:
                if ship["exemptions"].get(reg["regulation_id"], False):
                    continue
                if reg["regulation_type"] == "access_ban" and ship["ship_type"] in (reg["banned_types"] or []):
                    blocked_reason = f"HARD_BANNED by '{reg['name']}' in {z['zone_name']}"
                    break
                if reg["regulation_type"] == "equipment_mandate" and reg["is_hard"]:
                    req_eq = reg["required_eq_id"]
                    if req_eq not in ship["equipment"] and req_eq not in net["obtainable_eq"]:
                        blocked_reason = (
                            f"MISSING UNOBTAINABLE EQUIPMENT '{reg['required_eq_name']}' "
                            f"required by '{reg['name']}'"
                        )
                        break
            if blocked_reason:
                break

        if blocked_reason:
            pruning_log.append(f"LEG PRUNED [{leg['name']}]: {blocked_reason}")
            continue

        G.add_edge(leg["orig_id"], leg["dest_id"], key=lid, **leg)

    return G, pruning_log


# ==============================================================================
# STAGE 3: MULTI-OBJECTIVE EVALUATION & PARETO DOMINANCE FILTER
# ==============================================================================
def evaluate_path(G: nx.MultiDiGraph, ship: dict, edge_path: list[tuple]) -> dict | None:
    owned_eq = set(ship["equipment"])
    total_nm = 0.0
    sail_hours = 0.0
    port_hours = 0.0
    total_fuel = 0.0
    discomfort_idx = 0.0
    safety_risk = 0.0
    total_berries = 0.0
    notes = []
    leg_names = []

    visited_ports = [edge_path[0][0]] + [v for _, v, _ in edge_path]

    # Helper to check/acquire required equipment at prior ports along this path
    def check_and_pay_port_rules(pid: str, is_origin: bool, is_intermediate: bool) -> bool:
        nonlocal port_hours, total_berries
        p = G.nodes[pid]
        if not is_origin:
            total_berries += p["docking_fee"]
        if is_intermediate:
            port_hours += p["turnaround_hours"]

        for reg in p["regulations"]:
            if ship["exemptions"].get(reg["regulation_id"], False):
                continue
            if reg["regulation_type"] == "fiscal_tariff":
                total_berries += reg["penalty_cost"]
                notes.append(f"Tariff@{p['name']}(+{int(reg['penalty_cost'])})")
            elif reg["regulation_type"] == "equipment_mandate" and reg["is_hard"]:
                req_eq = reg["required_eq_id"]
                if req_eq not in owned_eq:
                    return False
        return True

    # Pre-scan which equipment future edges/ports on this path will require
    needed_later = set()
    for u, v, key in edge_path:
        if G.edges[u, v, key]["required_mode"] == "submersible_coated":
            needed_later.add("EQ_COATING_01")
        for reg in G.nodes[v]["regulations"]:
            if reg["regulation_type"] == "equipment_mandate" and reg["is_hard"]:
                if not ship["exemptions"].get(reg["regulation_id"], False):
                    needed_later.add(reg["required_eq_id"])

    # Walk the path step-by-step
    for idx, (u, v, key) in enumerate(edge_path):
        # Acquire any needed equipment offered at departure port u
        u_port = G.nodes[u]
        for eq_id in list(needed_later - owned_eq):
            if eq_id in u_port["enables"]:
                srv = u_port["enables"][eq_id]
                owned_eq.add(eq_id)
                port_hours += srv["duration_hours"]
                total_berries += srv["service_fee"]
                notes.append(f"{srv['service_name']}@{u_port['name']}(+{srv['duration_hours']}h)")

        # Evaluate leg e
        leg = G.edges[u, v, key]
        if leg["required_mode"] == "submersible_coated" and "EQ_COATING_01" not in owned_eq:
            return None

        leg_hours = leg["distance"] / ship["cruising_speed"]
        fuel_mult = 1.0
        comfort_mult = 1.0
        leg_risk = 0.0

        for z in leg["zones"]:
            exp = z["exposure_ratio"]
            fuel_mult += exp * (z["fuel_pen"] - 1.0)
            comfort_mult += exp * (z["comfort_pen"] - 1.0)
            for h in z["hazards"]:
                mit_lvl = ship["mitigations"].get(h["hazard_id"], "None")
                leg_risk += exp * h["base_risk"] * h["risk_mult"] * MITIGATION_FACTOR[mit_lvl]

        total_nm += leg["distance"]
        sail_hours += leg_hours
        total_fuel += leg_hours * ship["fuel_consumption_rate"] * fuel_mult
        discomfort_idx += leg_hours * (comfort_mult - 1.0)
        safety_risk += leg_risk
        leg_names.append(leg["name"])

        # Evaluate arrival port v
        is_intermediate = idx < len(edge_path) - 1
        if not check_and_pay_port_rules(v, is_origin=False, is_intermediate=is_intermediate):
            return None

    return {
        "corridor": " -> ".join(leg_names),
        "ports": " -> ".join(G.nodes[p]["name"] for p in visited_ports),
        "total_nm": round(total_nm, 1),
        "total_hours": round(sail_hours + port_hours, 2),
        "total_fuel": round(total_fuel, 2),
        "emissions": round(total_fuel * ship["emission_factor"], 1),
        "discomfort_idx": round(discomfort_idx, 2),
        "safety_risk": round(safety_risk, 2),
        "total_berries": round(total_berries, 1),
        "fuel_ok": "OK" if total_fuel <= ship["fuel_capacity"] else "REFUEL",
        "notes": "; ".join(notes) if notes else "None",
    }


def dominates(a: dict, b: dict) -> bool:
    return all(a[k] <= b[k] for k in OBJECTIVES) and any(a[k] < b[k] for k in OBJECTIVES)


def tag_pareto_frontier(candidates: list[dict]) -> list[dict]:
    for i, cand in enumerate(candidates):
        dominators = [
            j + 1 for j, other in enumerate(candidates) if i != j and dominates(other, cand)
        ]
        cand["pareto_status"] = "PARETO-OPTIMAL" if not dominators else f"DOMINATED by #{dominators[0]}"
    return candidates


def recommend_by_stakeholder(pareto_routes: list[dict]) -> list[tuple[str, str, float]]:
    if not pareto_routes:
        return []
    bounds = {
        k: (min(r[k] for r in pareto_routes), max(r[k] for r in pareto_routes))
        for k in OBJECTIVES
    }
    recs = []
    for profile, weights in STAKEHOLDER_PROFILES.items():
        best_route = None
        best_score = float("inf")
        for r in pareto_routes:
            score = 0.0
            for k, w in weights.items():
                lo, hi = bounds[k]
                norm = 0.0 if hi == lo else (r[k] - lo) / (hi - lo)
                score += w * norm
            if score < best_score:
                best_score = score
                best_route = r["corridor"]
        recs.append((profile, best_route, round(best_score, 3)))
    return recs


def run_scenario(driver, net: dict, ship_id: str, origin_id: str, dest_id: str) -> None:
    ship = fetch_ship_context(driver, ship_id)
    G, pruning_log = build_feasible_digraph(ship, net)
    orig_name = net["ports"][origin_id]["name"]
    dest_name = net["ports"][dest_id]["name"]

    print(f"\n{'=' * 112}")
    print(f"SCENARIO: {ship['name']} ({ship['ship_type']}) | {orig_name} -> {dest_name}")
    print(f"{'=' * 112}")

    print("1. KG-Driven Pre-Solver Pruning Log:")
    for msg in pruning_log:
        print(f"   - {msg}")

    if origin_id not in G or dest_id not in G:
        print("\n2. Result: NO FEASIBLE VOYAGE (Origin or Destination blocked by hard KG constraint).")
        return

    raw_paths = list(nx.all_simple_edge_paths(G, source=origin_id, target=dest_id))
    evaluated = [res for p in raw_paths if (res := evaluate_path(G, ship, p)) is not None]
    evaluated.sort(key=lambda r: r["total_hours"])
    evaluated = tag_pareto_frontier(evaluated)

    print(f"\n2. Evaluated Feasible Voyages ({len(evaluated)} found):")
    cols = ["#", "pareto_status", "total_hours", "total_fuel", "emissions", "discomfort_idx", "safety_risk", "total_berries", "corridor"]
    rows = [[str(i + 1)] + [str(r[c]) for c in cols[1:]] for i, r in enumerate(evaluated)]
    widths = [max(len(c), *(len(row[i]) for row in rows)) for i, c in enumerate(cols)]
    print("   " + " | ".join(c.ljust(widths[i]) for i, c in enumerate(cols)))
    print("   " + "-+-".join("-" * w for w in widths))
    for row in rows:
        print("   " + " | ".join(row[i].ljust(widths[i]) for i, _ in enumerate(cols)))

    pareto_only = [r for r in evaluated if r["pareto_status"] == "PARETO-OPTIMAL"]
    print(f"\n3. Stakeholder Decision Support Recommendations (from {len(pareto_only)} Pareto-Optimal Routes):")
    for profile, corridor, score in recommend_by_stakeholder(pareto_only):
        print(f"   - {profile:<32} => {corridor} (normalized cost: {score})")


if __name__ == "__main__":
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        driver.verify_connectivity()
        network = fetch_network_facts(driver)
        run_scenario(driver, network, "SHIP_SUNNY_01", "PORT_WATER7_01", "PORT_FISHMAN_01")
        run_scenario(driver, network, "SHIP_MARINE_01", "PORT_WATER7_01", "PORT_FISHMAN_01")
        run_scenario(driver, network, "SHIP_MARINE_01", "PORT_ALABASTA_01", "PORT_FISHMAN_01")



populate_nodes.cypher

// ==============================================================================
// PHASE 2 - STEP 8: POPULATE INITIAL NODES (31 NODES ACROSS 9 ENTITIES)
// ==============================================================================

// ------------------------------------------------------------------------------
// 1. SHIPS (3 Initial Vessels: Open-Ocean, Naval Seastone, Sea Train)
// ------------------------------------------------------------------------------
MERGE (s1:Ship {ship_id: "SHIP_SUNNY_01"})
SET s1.name = "Thousand Sunny",
    s1.ship_type = "brigantine_sloop",
    s1.navigation_mode = "open_ocean",
    s1.draft = 4.5,
    s1.max_speed = 28.0,
    s1.cruising_speed = 18.0,
    s1.fuel_capacity = 12000.0,
    s1.fuel_type = "cola",
    s1.fuel_consumption_rate = 140.0,
    s1.emission_factor = 12.5,
    s1.hull_strength = 9,
    s1.passenger_capacity = 50,
    s1.passenger_comfort_rating = 8.5,
    s1.data_origin = "mixed";

MERGE (s2:Ship {ship_id: "SHIP_MARINE_01"})
SET s2.name = "Marine Battleship",
    s2.ship_type = "battleship",
    s2.navigation_mode = "open_ocean",
    s2.draft = 7.2,
    s2.max_speed = 22.0,
    s2.cruising_speed = 15.0,
    s2.fuel_capacity = 45000.0,
    s2.fuel_type = "wind_hybrid",
    s2.fuel_consumption_rate = 320.0,
    s2.emission_factor = 28.0,
    s2.hull_strength = 8,
    s2.passenger_capacity = 800,
    s2.passenger_comfort_rating = 6.0,
    s2.data_origin = "mixed";

MERGE (s3:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
SET s3.name = "Puffing Tom",
    s3.ship_type = "sea_train",
    s3.navigation_mode = "sea_rail",
    s3.draft = 3.0,
    s3.max_speed = 35.0,
    s3.cruising_speed = 30.0,
    s3.fuel_capacity = 18000.0,
    s3.fuel_type = "coal_steam",
    s3.fuel_consumption_rate = 260.0,
    s3.emission_factor = 42.0,
    s3.hull_strength = 7,
    s3.passenger_capacity = 300,
    s3.passenger_comfort_rating = 7.5,
    s3.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 2. PORTS (4 Initial Ports of Call)
// ------------------------------------------------------------------------------
MERGE (p1:Port {port_id: "PORT_WATER7_01"})
SET p1.name = "Water 7",
    p1.region = "Paradise",
    p1.latitude = 14.25,
    p1.longitude = 112.80,
    p1.max_draft = 12.0,
    p1.docking_fee = 15000.0,
    p1.port_capacity = 25,
    p1.min_turnaround_hours = 6.0,
    p1.operating_window = "06:00-22:00",
    p1.data_origin = "mixed";

MERGE (p2:Port {port_id: "PORT_ALABASTA_01"})
SET p2.name = "Alabasta",
    p2.region = "Paradise",
    p2.latitude = 11.40,
    p2.longitude = 104.50,
    p2.max_draft = 6.5,
    p2.docking_fee = 8000.0,
    p2.port_capacity = 18,
    p2.min_turnaround_hours = 4.0,
    p2.operating_window = "00:00-24:00",
    p2.data_origin = "mixed";

MERGE (p3:Port {port_id: "PORT_SABAODY_01"})
SET p3.name = "Sabaody Archipelago",
    p3.region = "Paradise",
    p3.latitude = 16.80,
    p3.longitude = 120.10,
    p3.max_draft = 15.0,
    p3.docking_fee = 25000.0,
    p3.port_capacity = 40,
    p3.min_turnaround_hours = 8.0,
    p3.operating_window = "00:00-24:00",
    p3.data_origin = "mixed";

MERGE (p4:Port {port_id: "PORT_FISHMAN_01"})
SET p4.name = "Fish-Man Island",
    p4.region = "Red Line Subsea",
    p4.latitude = 16.85,
    p4.longitude = 120.15,
    p4.max_draft = 20.0,
    p4.docking_fee = 12000.0,
    p4.port_capacity = 20,
    p4.min_turnaround_hours = 6.0,
    p4.operating_window = "00:00-24:00",
    p4.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 3. WEATHER ZONES (4 Initial Maritime Zones)
// ------------------------------------------------------------------------------
MERGE (z1:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
SET z1.name = "Calm Belt",
    z1.region = "Grand Line Border",
    z1.wave_height = 0.1,
    z1.wind_speed = 0.0,
    z1.visibility = 8.0,
    z1.sea_current_speed = 0.5,
    z1.sea_current_direction = "None",
    z1.navigation_difficulty = 9,
    z1.fuel_penalty_factor = 1.8,
    z1.comfort_penalty_factor = 1.4,
    z1.data_origin = "mixed";

MERGE (z2:WeatherZone {zone_id: "ZONE_FLORIAN_01"})
SET z2.name = "Florian Triangle",
    z2.region = "Paradise",
    z2.wave_height = 2.4,
    z2.wind_speed = 12.0,
    z2.visibility = 0.1,
    z2.sea_current_speed = 2.5,
    z2.sea_current_direction = "Variable",
    z2.navigation_difficulty = 8,
    z2.fuel_penalty_factor = 1.35,
    z2.comfort_penalty_factor = 1.7,
    z2.data_origin = "mixed";

MERGE (z3:WeatherZone {zone_id: "ZONE_ENIES_01"})
SET z3.name = "Enies Lobby Waters",
    z3.region = "Paradise",
    z3.wave_height = 3.2,
    z3.wind_speed = 24.0,
    z3.visibility = 6.0,
    z3.sea_current_speed = 6.5,
    z3.sea_current_direction = "NE",
    z3.navigation_difficulty = 7,
    z3.fuel_penalty_factor = 1.25,
    z3.comfort_penalty_factor = 1.5,
    z3.data_origin = "mixed";

MERGE (z4:WeatherZone {zone_id: "ZONE_PUNK_HAZARD_01"})
SET z4.name = "Punk Hazard Waters",
    z4.region = "New World",
    z4.wave_height = 4.8,
    z4.wind_speed = 34.0,
    z4.visibility = 2.5,
    z4.sea_current_speed = 5.0,
    z4.sea_current_direction = "N",
    z4.navigation_difficulty = 9,
    z4.fuel_penalty_factor = 1.65,
    z4.comfort_penalty_factor = 1.9,
    z4.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 4. REGULATIONS (4 Initial Maritime Rules & Tariffs)
// ------------------------------------------------------------------------------
MERGE (r1:Regulation {regulation_id: "REG_COATING_FMI_01"})
SET r1.name = "Fish-Man Island Coating Mandate",
    r1.description = "Vessels descending to Fish-Man Island must possess active Yarukiman bubble coating.",
    r1.regulation_type = "equipment_mandate",
    r1.jurisdiction_scope = "Local Port Authority / Physical Law",
    r1.is_hard_constraint = true,
    r1.penalty_cost = 0.0,
    r1.banned_ship_types = [],
    r1.effective_condition = "always",
    r1.severity_level = "Critical",
    r1.data_origin = "mixed";

MERGE (r2:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
SET r2.name = "Calm Belt Seastone Hull Requirement",
    r2.description = "Crossing the Calm Belt requires Seastone hull plating to prevent Sea King detection.",
    r2.regulation_type = "equipment_mandate",
    r2.jurisdiction_scope = "Physical Law / Naval Doctrine",
    r2.is_hard_constraint = true,
    r2.penalty_cost = 0.0,
    r2.banned_ship_types = [],
    r2.effective_condition = "always",
    r2.severity_level = "Critical",
    r2.data_origin = "mixed";

MERGE (r3:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
SET r3.name = "Buster Call Zone Restrictions",
    r3.description = "Non-naval vessels are strictly barred from entering active Buster Call exclusion waters.",
    r3.regulation_type = "access_ban",
    r3.jurisdiction_scope = "World Government",
    r3.is_hard_constraint = true,
    r3.penalty_cost = 0.0,
    r3.banned_ship_types = ["brigantine_sloop", "galleon", "cruise_liner"],
    r3.effective_condition = "active_buster_call",
    r3.severity_level = "Critical",
    r3.data_origin = "mixed";

MERGE (r4:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
SET r4.name = "Tenryuubito Tribute Tax",
    r4.description = "Mandatory Celestial Dragon transit tariff levied on non-exempt vessels near Sabaody/Red Line.",
    r4.regulation_type = "fiscal_tariff",
    r4.jurisdiction_scope = "World Government",
    r4.is_hard_constraint = false,
    r4.penalty_cost = 100000.0,
    r4.banned_ship_types = [],
    r4.effective_condition = "always",
    r4.severity_level = "High",
    r4.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 5. SUPPORTING ENABLER & NETWORK NODES (16 Nodes from Approved Ontology)
// ------------------------------------------------------------------------------
// Equipment (4)
MERGE (e1:Equipment {equipment_id: "EQ_COATING_01"})
SET e1.name = "Yarukiman Bubble Coating",
    e1.category = "hull_protection",
    e1.description = "Resin membrane enclosing a ship for underwater descent to Fish-Man Island.",
    e1.is_consumable = true,
    e1.data_origin = "canonical";

MERGE (e2:Equipment {equipment_id: "EQ_SEASTONE_01"})
SET e2.name = "Seastone Hull Plating",
    e2.category = "hull_protection",
    e2.description = "Kairoseki-lined keel that emits ocean energy, masking the vessel from Sea Kings.",
    e2.is_consumable = false,
    e2.data_origin = "canonical";

MERGE (e3:Equipment {equipment_id: "EQ_LOGPOSE_01"})
SET e3.name = "Grand Line Log Pose",
    e3.category = "navigation",
    e3.description = "Specialized compass calibrated to island magnetic fields.",
    e3.is_consumable = false,
    e3.data_origin = "canonical";

MERGE (e4:Equipment {equipment_id: "EQ_FOGBEACON_01"})
SET e4.name = "High-Intensity Fog Beacon",
    e4.category = "navigation",
    e4.description = "Long-range optical and acoustic beacon for dense fog navigation.",
    e4.is_consumable = false,
    e4.data_origin = "simulated";

// Services (3)
MERGE (sv1:Service {service_id: "SRV_COATING_01"})
SET sv1.name = "Ship Bubble Coating",
    sv1.category = "compliance_prep",
    sv1.description = "Application of Yarukiman mangrove resin coating by certified mechanics.",
    sv1.data_origin = "canonical";

MERGE (sv2:Service {service_id: "SRV_REPAIR_01"})
SET sv2.name = "Shipyard Hull Repair",
    sv2.category = "maintenance",
    sv2.description = "Full structural drydock inspection, timber replacement, and hull reinforcement.",
    sv2.data_origin = "canonical";

MERGE (sv3:Service {service_id: "SRV_LOGRESET_01"})
SET sv3.name = "Log Pose Magnetic Reset",
    sv3.category = "navigation_calibration",
    sv3.description = "Recording island magnetic signature to lock onto the next Grand Line island.",
    sv3.data_origin = "canonical";

// NavigationHazards (3)
MERGE (h1:NavigationHazard {hazard_id: "HAZ_SEAKING_01"})
SET h1.name = "Sea King Nest",
    h1.hazard_type = "biological",
    h1.base_risk_score = 10,
    h1.description = "Colossal marine beasts capable of destroying unshielded hulls instantly.",
    h1.data_origin = "mixed";

MERGE (h2:NavigationHazard {hazard_id: "HAZ_FOG_01"})
SET h2.name = "Supernatural Dense Fog",
    h2.hazard_type = "atmospheric",
    h2.base_risk_score = 7,
    h2.description = "Near-zero visibility conditions causing disorientation and collision risk.",
    h2.data_origin = "mixed";

MERGE (h3:NavigationHazard {hazard_id: "HAZ_THERMAL_01"})
SET h3.name = "Extreme Thermal & Current Shear",
    h3.hazard_type = "atmospheric",
    h3.base_risk_score = 8,
    h3.description = "Violent clash of freezing and blazing currents destabilizing hulls and passenger comfort.",
    h3.data_origin = "mixed";

// Legs (4)
MERGE (l1:Leg {leg_id: "LEG_ALA_W7_01"})
SET l1.name = "Alabasta -> Water 7",
    l1.distance = 620.0,
    l1.base_travel_hours = 41.3,
    l1.required_navigation_mode = "open_ocean",
    l1.min_depth = 15.0,
    l1.data_origin = "mixed";

MERGE (l2:Leg {leg_id: "LEG_W7_SAB_01"})
SET l2.name = "Water 7 -> Sabaody Archipelago",
    l2.distance = 840.0,
    l2.base_travel_hours = 56.0,
    l2.required_navigation_mode = "open_ocean",
    l2.min_depth = 20.0,
    l2.data_origin = "mixed";

MERGE (l3:Leg {leg_id: "LEG_SAB_FMI_01"})
SET l3.name = "Sabaody Archipelago -> Fish-Man Island",
    l3.distance = 55.0,
    l3.base_travel_hours = 3.7,
    l3.required_navigation_mode = "submersible_coated",
    l3.data_origin = "mixed";

MERGE (l4:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
SET l4.name = "Water 7 -> Enies Lobby Sea Rail",
    l4.distance = 180.0,
    l4.base_travel_hours = 6.0,
    l4.required_navigation_mode = "sea_rail",
    l4.data_origin = "mixed";

// Routes (2)
MERGE (rt1:Route {route_id: "RTE_W7_FMI_STD"})
SET rt1.name = "Water 7 to Fish-Man Island via Sabaody",
    rt1.route_type = "standard_voyage",
    rt1.allowed_navigation_modes = ["open_ocean", "submersible_coated"],
    rt1.total_distance = 895.0,
    rt1.estimated_duration_hours = 67.7,
    rt1.status = "active",
    rt1.data_origin = "derived";

MERGE (rt2:Route {route_id: "RTE_ALA_FMI_FULL"})
SET rt2.name = "Alabasta to Fish-Man Island Multi-Stop Corridor",
    rt2.route_type = "standard_voyage",
    rt2.allowed_navigation_modes = ["open_ocean", "submersible_coated"],
    rt2.total_distance = 1515.0,
    rt2.estimated_duration_hours = 115.0,
    rt2.status = "active",
    rt2.data_origin = "derived";




populate_relationships.cypher :
// ==============================================================================
// PHASE 2 - STEP 9: CREATE RELATIONSHIPS (55 EDGES ACROSS 16 ONTOLOGY PATTERNS)
// ==============================================================================

// ------------------------------------------------------------------------------
// 1. ROUTE -> PORT (DEPARTS_FROM, ARRIVES_AT) [4 relationships]
// ------------------------------------------------------------------------------
MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (rt)-[:DEPARTS_FROM]->(p);

MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (rt)-[:ARRIVES_AT]->(p);

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (p:Port {port_id: "PORT_ALABASTA_01"})
MERGE (rt)-[:DEPARTS_FROM]->(p);

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (rt)-[:ARRIVES_AT]->(p);

// ------------------------------------------------------------------------------
// 2. ROUTE -> LEG (CONTAINS_LEG {sequence_order}) [5 relationships]
// ------------------------------------------------------------------------------
// Route 1: Water 7 -> Sabaody -> Fish-Man Island
MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 1;

MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 2;

// Route 2: Alabasta -> Water 7 -> Sabaody -> Fish-Man Island (reuses Legs 2 & 3)
MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 1;

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 2;

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 3;

// ------------------------------------------------------------------------------
// 3. LEG -> PORT (DEPARTS_FROM, ARRIVES_AT) [7 relationships]
//    Note: LEG_W7_EL_RAIL_01 intentionally omits ARRIVES_AT (Enies Lobby port
//    not yet in 4-port starter set) to test missing-link detection in Step 12.
// ------------------------------------------------------------------------------
MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MATCH (p:Port {port_id: "PORT_ALABASTA_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

// ------------------------------------------------------------------------------
// 4. LEG -> WEATHERZONE (CROSSES {exposure_ratio}) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_FLORIAN_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.45;

MATCH (l:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.35;

// ------------------------------------------------------------------------------
// 5. WEATHERZONE -> NAVIGATIONHAZARD (HAS_HAZARD) [3 relationships]
// ------------------------------------------------------------------------------
MATCH (z:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_SEAKING_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "Critical",
    r.risk_multiplier = 2.5;

MATCH (z:WeatherZone {zone_id: "ZONE_FLORIAN_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_FOG_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "High",
    r.risk_multiplier = 1.8;

MATCH (z:WeatherZone {zone_id: "ZONE_PUNK_HAZARD_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_THERMAL_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "Critical",
    r.risk_multiplier = 2.2;

// ------------------------------------------------------------------------------
// 6. REGULATION -> WEATHERZONE | PORT (APPLIES_TO) [4 relationships]
// ------------------------------------------------------------------------------
MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
MERGE (reg)-[:APPLIES_TO]->(z);

MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (reg)-[:APPLIES_TO]->(z);

MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (reg)-[:APPLIES_TO]->(p);

MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (reg)-[:APPLIES_TO]->(p);

// ------------------------------------------------------------------------------
// 7. SHIP -> REGULATION (SUBJECT_TO {exemption_status}) [10 relationships]
// ------------------------------------------------------------------------------
// Thousand Sunny (non-exempt from all 4 regulations)
MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

// Marine Battleship (subject to physical laws, exempt from WG bans & taxes)
MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = true;

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = true;

// Puffing Tom (civilian Sea Train operating in Paradise / Enies Lobby waters)
MATCH (s:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

// ------------------------------------------------------------------------------
// 8. REGULATION -> EQUIPMENT (REQUIRES) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MATCH (eq:Equipment {equipment_id: "EQ_COATING_01"})
MERGE (reg)-[:REQUIRES]->(eq);

MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MATCH (eq:Equipment {equipment_id: "EQ_SEASTONE_01"})
MERGE (reg)-[:REQUIRES]->(eq);

// ------------------------------------------------------------------------------
// 9. SHIP -> EQUIPMENT (HAS_EQUIPMENT {operational_status}) [4 relationships]
// ------------------------------------------------------------------------------
// Thousand Sunny carries Log Pose + Fog Beacon (intentionally lacks Coating & Seastone)
MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (eq:Equipment {equipment_id: "EQ_LOGPOSE_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (eq:Equipment {equipment_id: "EQ_FOGBEACON_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

// Marine Battleship carries Seastone Hull Plating + Log Pose
MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (eq:Equipment {equipment_id: "EQ_SEASTONE_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (eq:Equipment {equipment_id: "EQ_LOGPOSE_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

// ------------------------------------------------------------------------------
// 10. EQUIPMENT -> NAVIGATIONHAZARD (MITIGATES) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (eq:Equipment {equipment_id: "EQ_SEASTONE_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_SEAKING_01"})
MERGE (eq)-[r:MITIGATES]->(h)
SET r.mitigation_level = "High";

MATCH (eq:Equipment {equipment_id: "EQ_FOGBEACON_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_FOG_01"})
MERGE (eq)-[r:MITIGATES]->(h)
SET r.mitigation_level = "Partial";

// ------------------------------------------------------------------------------
// 11. PORT -> SERVICE (PROVIDES {service_fee, duration_hours, is_available}) [7]
// ------------------------------------------------------------------------------
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 30000.0,
    r.duration_hours = 24.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_WATER7_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 168.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_ALABASTA_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 24.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MATCH (sv:Service {service_id: "SRV_COATING_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 50000.0,
    r.duration_hours = 72.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 40000.0,
    r.duration_hours = 36.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 12.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 12.0,
    r.is_available = true;

// ------------------------------------------------------------------------------
// 12. SERVICE -> EQUIPMENT (ENABLES) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (sv:Service {service_id: "SRV_COATING_01"})
MATCH (eq:Equipment {equipment_id: "EQ_COATING_01"})
MERGE (sv)-[:ENABLES]->(eq);

MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MATCH (eq:Equipment {equipment_id: "EQ_LOGPOSE_01"})
MERGE (sv)-[:ENABLES]->(eq);

// ------------------------------------------------------------------------------
// 13. SHIP -> SERVICE (REQUIRES {priority}) [3 relationships]
// ------------------------------------------------------------------------------
MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (sv:Service {service_id: "SRV_COATING_01"})
MERGE (s)-[r:REQUIRES]->(sv)
SET r.priority = "Mandatory";

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (s)-[r:REQUIRES]->(sv)
SET r.priority = "Routine";

MATCH (s:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (s)-[r:REQUIRES]->(sv)
SET r.priority = "Recommended";





run_competency_queries.py :
import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

QUERIES = [
    (
        "CQ1: Physical Port Draft Feasibility (ship.draft <= port.max_draft)",
        """
        MATCH (s:Ship), (p:Port)
        RETURN s.name AS ship,
               s.draft AS ship_draft_m,
               p.name AS port,
               p.max_draft AS port_max_draft_m,
               round(p.max_draft - s.draft, 2) AS clearance_m,
               CASE
                   WHEN s.draft <= p.max_draft THEN "FEASIBLE"
                   ELSE "BLOCKED_DRAFT"
               END AS draft_status
        ORDER BY clearance_m ASC, ship, port
        """,
    ),
    (
        "CQ2: Leg Navigation Mode Compatibility & Hazard Mitigation",
        """
        MATCH (s:Ship), (l:Leg)
        OPTIONAL MATCH (l)-[:CROSSES]->(z:WeatherZone)-[:HAS_HAZARD]->(h:NavigationHazard)
        OPTIONAL MATCH (s)-[:HAS_EQUIPMENT {operational_status: "active"}]->(eq:Equipment)-[mit:MITIGATES]->(h)
        RETURN s.name AS ship,
               s.navigation_mode AS ship_mode,
               l.name AS leg,
               l.required_navigation_mode AS leg_mode,
               CASE
                   WHEN s.navigation_mode = l.required_navigation_mode THEN "DIRECT_MATCH"
                   WHEN s.navigation_mode = "open_ocean" AND l.required_navigation_mode = "submersible_coated" THEN "REQUIRES_COATING_MODE"
                   ELSE "INCOMPATIBLE_MODE"
               END AS mode_status,
               coalesce(h.name, "None Mapped") AS leg_hazard,
               coalesce(mit.mitigation_level, CASE WHEN h IS NULL THEN "N/A" ELSE "UNMITIGATED" END) AS mitigation
        ORDER BY ship, leg
        """,
    ),
    (
        "CQ3: Hard Equipment Mandate Compliance Audit",
        """
        MATCH (s:Ship)-[sub:SUBJECT_TO]->(reg:Regulation)-[:REQUIRES]->(eq:Equipment)
        MATCH (reg)-[:APPLIES_TO]->(target)
        OPTIONAL MATCH (s)-[he:HAS_EQUIPMENT]->(eq)
        RETURN s.name AS ship,
               reg.name AS regulation,
               target.name AS applies_to,
               eq.name AS required_equipment,
               CASE
                   WHEN sub.exemption_status = true THEN "EXEMPT"
                   WHEN he IS NOT NULL AND he.operational_status = "active" THEN "COMPLIANT"
                   ELSE "NON_COMPLIANT"
               END AS compliance_status
        ORDER BY ship, compliance_status, regulation
        """,
    ),
    (
        "CQ4: Multi-Hop Compliance Gap -> Port Stopover Resolution",
        """
        MATCH (s:Ship)-[sub:SUBJECT_TO {exemption_status: false}]->(reg:Regulation)-[:REQUIRES]->(eq:Equipment)
        WHERE reg.is_hard_constraint = true
          AND NOT EXISTS { (s)-[:HAS_EQUIPMENT {operational_status: "active"}]->(eq) }
        MATCH (reg)-[:APPLIES_TO]->(target)
        OPTIONAL MATCH (port:Port)-[prov:PROVIDES {is_available: true}]->(srv:Service)-[:ENABLES]->(eq)
        RETURN s.name AS ship,
               target.name AS restricted_target,
               eq.name AS missing_equipment,
               coalesce(port.name, "NO_PORT_SERVICE") AS stopover_port,
               coalesce(srv.name, "N/A") AS enabling_service,
               CASE WHEN port IS NOT NULL THEN prov.service_fee + port.docking_fee ELSE null END AS stopover_berries,
               CASE WHEN port IS NOT NULL THEN prov.duration_hours + port.min_turnaround_hours ELSE null END AS stopover_hours
        ORDER BY ship, restricted_target
        """,
    ),
    (
        "CQ5: Access Bans & Fiscal Tariffs (Exemption-Aware)",
        """
        MATCH (s:Ship)-[sub:SUBJECT_TO]->(reg:Regulation)-[:APPLIES_TO]->(target)
        WHERE reg.regulation_type IN ["access_ban", "fiscal_tariff"]
        RETURN s.name AS ship,
               s.ship_type AS ship_type,
               target.name AS target_location,
               reg.name AS regulation,
               sub.exemption_status AS exempt,
               CASE
                   WHEN sub.exemption_status = true THEN "EXEMPT"
                   WHEN reg.regulation_type = "access_ban" AND s.ship_type IN reg.banned_ship_types THEN "HARD_BANNED"
                   WHEN reg.regulation_type = "access_ban" THEN "ALLOWED_TYPE"
                   WHEN reg.regulation_type = "fiscal_tariff" THEN "TARIFF_APPLIES"
                   ELSE "CHECK_REQUIRED"
               END AS outcome,
               CASE
                   WHEN sub.exemption_status = true THEN 0.0
                   ELSE reg.penalty_cost
               END AS effective_penalty
        ORDER BY target_location, ship
        """,
    ),
    (
        "CQ6: Multi-Objective Route Evaluation for Thousand Sunny (OR Bridge)",
        """
        MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
        MATCH (rt:Route)-[:CONTAINS_LEG]->(l:Leg)
        OPTIONAL MATCH (l)-[cr:CROSSES]->(z:WeatherZone)
        WITH s, rt, l,
             1.0 + sum(coalesce(cr.exposure_ratio * (z.fuel_penalty_factor - 1.0), 0.0)) AS fuel_mult,
             1.0 + sum(coalesce(cr.exposure_ratio * (z.comfort_penalty_factor - 1.0), 0.0)) AS comfort_mult
        WITH s, rt, l,
             l.distance / s.cruising_speed AS leg_hours,
             (l.distance / s.cruising_speed) * s.fuel_consumption_rate * fuel_mult AS leg_fuel,
             comfort_mult
        WITH s, rt,
             count(l) AS legs,
             sum(l.distance) AS total_nm,
             sum(leg_hours) AS sail_hrs,
             sum(leg_fuel) AS est_fuel,
             avg(comfort_mult) AS avg_comfort_pen
        RETURN rt.route_id AS route_id,
               legs,
               round(total_nm, 1) AS total_nm,
               round(sail_hrs, 2) AS sail_hrs,
               round(est_fuel, 2) AS est_fuel,
               s.fuel_capacity AS tank_cap,
               CASE
                   WHEN est_fuel <= s.fuel_capacity THEN "SINGLE_TANK_OK"
                   ELSE "REFUEL_REQUIRED"
               END AS fuel_status,
               round(est_fuel * s.emission_factor, 1) AS est_emissions,
               round(avg_comfort_pen, 3) AS avg_comfort_pen
        ORDER BY total_nm ASC
        """,
    ),
]


def print_table(title: str, keys: list[str], rows: list[dict]) -> None:
    print(f"\n{'=' * 95}\n{title}\n{'=' * 95}")
    if not rows:
        print("  (No records returned)")
        return
    str_rows = [[str(row[k]) for k in keys] for row in rows]
    widths = [max(len(k), *(len(r[i]) for r in str_rows)) for i, k in enumerate(keys)]
    header = " | ".join(k.ljust(widths[i]) for i, k in enumerate(keys))
    sep = "-+-".join("-" * w for w in widths)
    print(header)
    print(sep)
    for r in str_rows:
        print(" | ".join(r[i].ljust(widths[i]) for i, _ in enumerate(keys)))


with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    for title, cypher in QUERIES:
        records, _, keys = driver.execute_query(cypher)
        print_table(title, keys, [r.data() for r in records])




run_expansion.py 
import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

cypher_file = base_dir / "expand_or_network.cypher"
if not cypher_file.is_file():
    raise FileNotFoundError(f"Could not find {cypher_file}.")

raw_text = cypher_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} expansion statements from {cypher_file.name}...")

    new_nodes = 0
    new_rels = 0
    for stmt in statements:
        _, summary, _ = driver.execute_query(stmt)
        new_nodes += summary.counters.nodes_created
        new_rels += summary.counters.relationships_created

    print(f"Newly created -> Nodes: {new_nodes} | Relationships: {new_rels}")

    total_nodes = driver.execute_query("MATCH (n) RETURN count(n) AS c")[0][0]["c"]
    total_rels = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS c")[0][0]["c"]
    print(f"Graph Totals  -> Nodes: {total_nodes} (Expected: 38) | Relationships: {total_rels} (Expected: 70)")




run_nodes.py:
import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

cypher_file = base_dir / "populate_nodes.cypher"
if not cypher_file.is_file():
    raise FileNotFoundError(f"Could not find {cypher_file}. Make sure you saved it!")

raw_text = cypher_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} MERGE statements from {cypher_file.name}...")

    created_total = 0
    for stmt in statements:
        _, summary, _ = driver.execute_query(stmt)
        created_total += summary.counters.nodes_created

    print(f"Nodes newly created in this run: {created_total}\n")

    # Verify node count by entity label
    records, _, _ = driver.execute_query(
        """
        MATCH (n)
        RETURN labels(n)[0] AS label, count(n) AS count
        ORDER BY label
        """
    )
    print("--- Node Counts by Entity Label ---")
    total_nodes = 0
    for row in records:
        print(f"  {row['label']}: {row['count']}")
        total_nodes += row["count"]
    print(f"  TOTAL NODES: {total_nodes}")

    # Verify provenance breakdown & confirm 0 relationships yet
    prov_records, _, _ = driver.execute_query(
        "MATCH (n) RETURN n.data_origin AS origin, count(n) AS count ORDER BY origin"
    )
    print("\n--- Data Provenance Breakdown ---")
    for row in prov_records:
        print(f"  {row['origin']}: {row['count']}")

    rel_records, _, _ = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS rels")
    print(f"\n--- Relationships Count: {rel_records[0]['rels']} (Expected: 0 before Step 9) ---")


run_relationships.py :
import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

cypher_file = base_dir / "populate_relationships.cypher"
if not cypher_file.is_file():
    raise FileNotFoundError(f"Could not find {cypher_file}. Make sure you saved it!")

raw_text = cypher_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} relationship MERGE statements from {cypher_file.name}...")

    created_rels = 0
    for stmt in statements:
        _, summary, _ = driver.execute_query(stmt)
        created_rels += summary.counters.relationships_created

    print(f"Relationships newly created in this run: {created_rels}\n")

    # Verify relationship counts by type
    rel_records, _, _ = driver.execute_query(
        """
        MATCH ()-[r]->()
        RETURN type(r) AS rel_type, count(r) AS count
        ORDER BY rel_type
        """
    )
    print("--- Relationship Counts by Type ---")
    total_rels = 0
    for row in rel_records:
        print(f"  {row['rel_type']}: {row['count']}")
        total_rels += row["count"]
    print(f"  TOTAL RELATIONSHIPS: {total_rels}")

    # Verify zero isolated nodes
    iso_records, _, _ = driver.execute_query(
        "MATCH (n) WHERE NOT (n)--() RETURN count(n) AS isolated_nodes"
    )
    print(f"\n--- Isolated Nodes: {iso_records[0]['isolated_nodes']} (Expected: 0) ---")






schema_setup.cypher:
// ==============================================================================
// 0. CLEANUP: DROP 15 LEGACY CONSTRAINTS FROM EARLIER DATABASE SNAPSHOT
// ==============================================================================
DROP CONSTRAINT ship_fuelprice_exists IF EXISTS;
DROP CONSTRAINT ship_fuelprice_type IF EXISTS;
DROP CONSTRAINT leg_fuelcost_exists IF EXISTS;
DROP CONSTRAINT leg_fuelcost_type IF EXISTS;
DROP CONSTRAINT reg_effectivefrom_exists IF EXISTS;
DROP CONSTRAINT reg_effectivefrom_type IF EXISTS;
DROP CONSTRAINT reg_penaltytype_exists IF EXISTS;
DROP CONSTRAINT reg_penaltytype_type IF EXISTS;
DROP CONSTRAINT observation_id_unique IF EXISTS;
DROP CONSTRAINT obs_origin_exists IF EXISTS;
DROP CONSTRAINT obs_timestamp_exists IF EXISTS;
DROP CONSTRAINT obs_currentspeed_type IF EXISTS;
DROP CONSTRAINT obs_visibility_type IF EXISTS;
DROP CONSTRAINT obs_waveheight_type IF EXISTS;
DROP CONSTRAINT obs_windspeed_type IF EXISTS;

// ==============================================================================
// 1. UNIQUENESS CONSTRAINTS (9 Entities)
// ==============================================================================
CREATE CONSTRAINT ship_id_unique IF NOT EXISTS FOR (n:Ship) REQUIRE n.ship_id IS UNIQUE;
CREATE CONSTRAINT port_id_unique IF NOT EXISTS FOR (n:Port) REQUIRE n.port_id IS UNIQUE;
CREATE CONSTRAINT zone_id_unique IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.zone_id IS UNIQUE;
CREATE CONSTRAINT regulation_id_unique IF NOT EXISTS FOR (n:Regulation) REQUIRE n.regulation_id IS UNIQUE;
CREATE CONSTRAINT route_id_unique IF NOT EXISTS FOR (n:Route) REQUIRE n.route_id IS UNIQUE;
CREATE CONSTRAINT leg_id_unique IF NOT EXISTS FOR (n:Leg) REQUIRE n.leg_id IS UNIQUE;
CREATE CONSTRAINT equipment_id_unique IF NOT EXISTS FOR (n:Equipment) REQUIRE n.equipment_id IS UNIQUE;
CREATE CONSTRAINT service_id_unique IF NOT EXISTS FOR (n:Service) REQUIRE n.service_id IS UNIQUE;
CREATE CONSTRAINT hazard_id_unique IF NOT EXISTS FOR (n:NavigationHazard) REQUIRE n.hazard_id IS UNIQUE;

// ==============================================================================
// 2. PROPERTY EXISTENCE CONSTRAINTS (18 Mandatory Attributes)
// ==============================================================================
CREATE CONSTRAINT ship_name_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT ship_origin_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.data_origin IS NOT NULL;
CREATE CONSTRAINT ship_draft_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.draft IS NOT NULL;
CREATE CONSTRAINT ship_navmode_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.navigation_mode IS NOT NULL;

CREATE CONSTRAINT port_name_exists IF NOT EXISTS FOR (n:Port) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT port_origin_exists IF NOT EXISTS FOR (n:Port) REQUIRE n.data_origin IS NOT NULL;
CREATE CONSTRAINT port_maxdraft_exists IF NOT EXISTS FOR (n:Port) REQUIRE n.max_draft IS NOT NULL;

CREATE CONSTRAINT zone_name_exists IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT zone_origin_exists IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.data_origin IS NOT NULL;

CREATE CONSTRAINT reg_name_exists IF NOT EXISTS FOR (n:Regulation) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT reg_origin_exists IF NOT EXISTS FOR (n:Regulation) REQUIRE n.data_origin IS NOT NULL;
CREATE CONSTRAINT reg_hard_exists IF NOT EXISTS FOR (n:Regulation) REQUIRE n.is_hard_constraint IS NOT NULL;

CREATE CONSTRAINT route_name_exists IF NOT EXISTS FOR (n:Route) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT leg_name_exists IF NOT EXISTS FOR (n:Leg) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT leg_distance_exists IF NOT EXISTS FOR (n:Leg) REQUIRE n.distance IS NOT NULL;
CREATE CONSTRAINT equip_name_exists IF NOT EXISTS FOR (n:Equipment) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT service_name_exists IF NOT EXISTS FOR (n:Service) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT hazard_name_exists IF NOT EXISTS FOR (n:NavigationHazard) REQUIRE n.name IS NOT NULL;

// ==============================================================================
// 3. PROPERTY TYPE CONSTRAINTS (15 Typed Attributes)
// ==============================================================================
CREATE CONSTRAINT ship_draft_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.draft IS :: FLOAT;
CREATE CONSTRAINT ship_maxspeed_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.max_speed IS :: FLOAT;
CREATE CONSTRAINT ship_fuelrate_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.fuel_consumption_rate IS :: FLOAT;
CREATE CONSTRAINT ship_emission_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.emission_factor IS :: FLOAT;
CREATE CONSTRAINT ship_hull_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.hull_strength IS :: INTEGER;

CREATE CONSTRAINT port_maxdraft_type IF NOT EXISTS FOR (n:Port) REQUIRE n.max_draft IS :: FLOAT;
CREATE CONSTRAINT port_fee_type IF NOT EXISTS FOR (n:Port) REQUIRE n.docking_fee IS :: FLOAT;
CREATE CONSTRAINT port_turnaround_type IF NOT EXISTS FOR (n:Port) REQUIRE n.min_turnaround_hours IS :: FLOAT;

CREATE CONSTRAINT zone_fuelpenalty_type IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.fuel_penalty_factor IS :: FLOAT;
CREATE CONSTRAINT zone_comfortpenalty_type IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.comfort_penalty_factor IS :: FLOAT;

CREATE CONSTRAINT reg_hard_type IF NOT EXISTS FOR (n:Regulation) REQUIRE n.is_hard_constraint IS :: BOOLEAN;
CREATE CONSTRAINT reg_penalty_type IF NOT EXISTS FOR (n:Regulation) REQUIRE n.penalty_cost IS :: FLOAT;
CREATE CONSTRAINT reg_banned_type IF NOT EXISTS FOR (n:Regulation) REQUIRE n.banned_ship_types IS :: LIST<STRING NOT NULL>;

CREATE CONSTRAINT leg_distance_type IF NOT EXISTS FOR (n:Leg) REQUIRE n.distance IS :: FLOAT;
CREATE CONSTRAINT leg_hours_type IF NOT EXISTS FOR (n:Leg) REQUIRE n.base_travel_hours IS :: FLOAT;

// ==============================================================================
// 4. RANGE INDEXES (6 Lookup Indexes)
// ==============================================================================
CREATE INDEX ship_name_idx IF NOT EXISTS FOR (n:Ship) ON (n.name);
CREATE INDEX ship_type_idx IF NOT EXISTS FOR (n:Ship) ON (n.ship_type);
CREATE INDEX port_name_idx IF NOT EXISTS FOR (n:Port) ON (n.name);
CREATE INDEX zone_name_idx IF NOT EXISTS FOR (n:WeatherZone) ON (n.name);
CREATE INDEX reg_name_idx IF NOT EXISTS FOR (n:Regulation) ON (n.name);
CREATE INDEX reg_type_idx IF NOT EXISTS FOR (n:Regulation) ON (n.regulation_type);





simulate_disruptiions.py
from pathlib import Path

import matplotlib.pyplot as plt
from neo4j import GraphDatabase

from optimize_milp import solve_maritime_milp
from optimize_voyage import (
    AUTH,
    URI,
    build_feasible_digraph,
    fetch_network_facts,
    fetch_ship_context,
)

BASE_DIR = Path(__file__).parent
OUT_DIR = BASE_DIR / "outputs"
OUT_DIR.mkdir(exist_ok=True)

SHIP_ID = "SHIP_SUNNY_01"
ORIGIN_ID = "PORT_ALABASTA_01"
DEST_ID = "PORT_FISHMAN_01"


def detect_corridor(leg_plan: list[tuple[str, float]]) -> str:
    names = " | ".join(name for name, _ in leg_plan)
    if "Calm Belt" in names:
        return "Calm Belt"
    if "Enies Lobby" in names:
        return "Enies Lobby"
    if "Trade-Wind" in names:
        return "Trade-Wind"
    return "Florian"


def diagnose_infeasibility(ship: dict, net: dict, dest_id: str) -> str:
    # Check hard equipment mandates required by destination port that neither ship nor any active port can satisfy
    dest_regs = net["ports"][dest_id]["regulations"]
    for reg in dest_regs:
        if reg["regulation_type"] == "equipment_mandate" and reg["is_hard"]:
            if not ship["exemptions"].get(reg["regulation_id"], False):
                eq_id = reg["required_eq_id"]
                if eq_id not in ship["equipment"] and eq_id not in net["obtainable_eq"]:
                    return (
                        f"BLOCKED: No active port provides '{reg['required_eq_name']}' "
                        f"(mandated by '{reg['name']}')"
                    )
    return "INFEASIBLE (fuel/network constraint)"


def evaluate_current_graph_state(driver, label: str) -> dict:
    net = fetch_network_facts(driver)
    ship = fetch_ship_context(driver, SHIP_ID)
    G, pruning_log = build_feasible_digraph(ship, net)
    speeds = [float(v) for v in range(10, int(ship["max_speed"]) + 1)]

    sol_fast = solve_maritime_milp(
        G, ship, ORIGIN_ID, DEST_ID, speeds=speeds, allow_refuel=False, objective_mode="min_time"
    )
    sol_eco = solve_maritime_milp(
        G, ship, ORIGIN_ID, DEST_ID, speeds=speeds, allow_refuel=True, objective_mode="min_fuel"
    )

    reason = None
    if sol_fast is None or sol_eco is None:
        reason = diagnose_infeasibility(ship, net, DEST_ID)

    for sol in (sol_fast, sol_eco):
        if sol is not None:
            sol["corridor"] = detect_corridor(sol["leg_plan"])

    return {
        "scenario": label,
        "pruned_count": len(pruning_log),
        "min_time": sol_fast,
        "min_fuel": sol_eco,
        "infeasible_reason": reason,
    }


SCENARIOS = [
    {
        "name": "0. Baseline",
        "apply": None,
        "rollback": None,
    },
    {
        "name": "1. Buster Call Lifted",
        "apply": """
            MATCH (r:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
            SET r.banned_ship_types = []
        """,
        "rollback": """
            MATCH (r:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
            SET r.banned_ship_types = ["brigantine_sloop", "galleon", "cruise_liner"]
        """,
    },
    {
        "name": "2. Trade-Wind Typhoon",
        "apply": """
            MATCH (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
            SET z.fuel_penalty_factor = 1.85,
                z.comfort_penalty_factor = 2.40
        """,
        "rollback": """
            MATCH (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
            SET z.fuel_penalty_factor = 1.05,
                z.comfort_penalty_factor = 1.05
        """,
    },
    {
        "name": "3. Sabaody Coating Outage",
        "apply": """
            MATCH (:Port {port_id: "PORT_SABAODY_01"})-[prov:PROVIDES]->(:Service {service_id: "SRV_COATING_01"})
            SET prov.is_available = false
        """,
        "rollback": """
            MATCH (:Port {port_id: "PORT_SABAODY_01"})-[prov:PROVIDES]->(:Service {service_id: "SRV_COATING_01"})
            SET prov.is_available = true
        """,
    },
    {
        "name": "4. Seastone Hull Retrofit",
        "apply": """
            MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
            MATCH (eq:Equipment {equipment_id: "EQ_SEASTONE_01"})
            MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
            SET r.operational_status = "active"
        """,
        "rollback": """
            MATCH (:Ship {ship_id: "SHIP_SUNNY_01"})-[r:HAS_EQUIPMENT]->(:Equipment {equipment_id: "EQ_SEASTONE_01"})
            DELETE r
        """,
    },
]


def print_results_table(title: str, results: list[dict], mode_key: str) -> None:
    print(f"\n{'=' * 114}\n{title}\n{'=' * 114}")
    cols = ["Scenario", "Corridor", "Hours", "Delta_h", "Fuel", "Discomf", "Risk", "Berries", "Leg Speeds"]
    base_h = results[0][mode_key]["total_hours"]
    rows = []

    for r in results:
        sol = r[mode_key]
        if sol is None:
            rows.append([r["scenario"], "INFEASIBLE", "-", "-", "-", "-", "-", "-", r["infeasible_reason"]])
        else:
            dh = sol["total_hours"] - base_h
            dh_str = "0.00" if abs(dh) < 1e-6 else f"{dh:+.2f}"
            rows.append([
                r["scenario"],
                sol["corridor"],
                f"{sol['total_hours']:.2f}",
                dh_str,
                f"{sol['total_fuel']:.2f}",
                f"{sol['discomfort']:.2f}",
                f"{sol['risk']:.2f}",
                f"{sol['berries']:.0f}",
                sol["speeds"],
            ])

    widths = [max(len(c), *(len(row[i]) for row in rows)) for i, c in enumerate(cols)]
    print("  " + " | ".join(c.ljust(widths[i]) for i, c in enumerate(cols)))
    print("  " + "-+-".join("-" * w for w in widths))
    for row in rows:
        print("  " + " | ".join(row[i].ljust(widths[i]) for i, _ in enumerate(cols)))


def plot_disruption_summary(results: list[dict]) -> Path:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=150)
    fig.suptitle(
        "Dynamic KG Disruption Impact on Thousand Sunny (Alabasta -> Fish-Man Island)",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )

    corridor_colors = {
        "Florian": "#ef4444",
        "Trade-Wind": "#10b981",
        "Enies Lobby": "#f59e0b",
        "Calm Belt": "#2563eb",
        "INFEASIBLE": "#9ca3af",
    }

    labels = [r["scenario"] for r in results]
    x = range(len(labels))

    # Panel 1: Min-Time Single-Tank Voyage Hours
    t_vals = [r["min_time"]["total_hours"] if r["min_time"] else 0.0 for r in results]
    t_cols = [corridor_colors[r["min_time"]["corridor"]] if r["min_time"] else corridor_colors["INFEASIBLE"] for r in results]
    bars1 = ax1.bar(x, t_vals, color=t_cols, edgecolor="black", width=0.58)
    ax1.axhline(t_vals[0], color="#334155", linestyle="--", linewidth=1.2, alpha=0.7)
    for bar, r in zip(bars1, results):
        if r["min_time"]:
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 2.5,
                f"{r['min_time']['total_hours']:.1f}h\n({r['min_time']['corridor']})",
                ha="center",
                va="bottom",
                fontsize=8,
                fontweight="bold",
            )
        else:
            ax1.text(
                bar.get_x() + bar.get_width() / 2,
                12,
                "BLOCKED\n(No Coating)",
                ha="center",
                va="bottom",
                fontsize=8.2,
                fontweight="bold",
                color="#b91c1c",
            )
    ax1.set_title("Profile A: Min-Time Single-Tank (<= 12,000 Cola)", fontsize=10.5, fontweight="bold")
    ax1.set_ylabel("Total Voyage Time (hours)")
    ax1.set_xticks(list(x))
    ax1.set_xticklabels(labels, rotation=16, ha="right", fontsize=8.5)
    ax1.set_ylim(0, max(t_vals) * 1.18)
    ax1.grid(axis="y", linestyle=":", alpha=0.6)

    # Panel 2: Min-Fuel Eco Burn
    f_vals = [r["min_fuel"]["total_fuel"] if r["min_fuel"] else 0.0 for r in results]
    f_cols = [corridor_colors[r["min_fuel"]["corridor"]] if r["min_fuel"] else corridor_colors["INFEASIBLE"] for r in results]
    bars2 = ax2.bar(x, f_vals, color=f_cols, edgecolor="black", width=0.58)
    ax2.axhline(f_vals[0], color="#334155", linestyle="--", linewidth=1.2, alpha=0.7)
    for bar, r in zip(bars2, results):
        if r["min_fuel"]:
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + 90,
                f"{r['min_fuel']['total_fuel']:.0f}\n({r['min_fuel']['corridor']})",
                ha="center",
                va="bottom",
                fontsize=8,
                fontweight="bold",
            )
        else:
            ax2.text(
                bar.get_x() + bar.get_width() / 2,
                350,
                "BLOCKED\n(No Coating)",
                ha="center",
                va="bottom",
                fontsize=8.2,
                fontweight="bold",
                color="#b91c1c",
            )
    ax2.set_title("Profile B: Min-Fuel Eco Slow-Steaming", fontsize=10.5, fontweight="bold")
    ax2.set_ylabel("Total Fuel Burn (Cola units)")
    ax2.set_xticks(list(x))
    ax2.set_xticklabels(labels, rotation=16, ha="right", fontsize=8.5)
    ax2.set_ylim(0, max(f_vals) * 1.18)
    ax2.grid(axis="y", linestyle=":", alpha=0.6)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    out_path = OUT_DIR / "disruption_impact_summary.png"
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def verify_clean_rollback(driver) -> None:
    nodes = driver.execute_query("MATCH (n) RETURN count(n) AS c").records[0]["c"]
    rels = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS c").records[0]["c"]
    state = driver.execute_query(
        """
        MATCH (r:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
        MATCH (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
        MATCH (:Port {port_id: "PORT_SABAODY_01"})-[prov:PROVIDES]->(:Service {service_id: "SRV_COATING_01"})
        MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
        RETURN size(r.banned_ship_types) AS banned_cnt,
               z.fuel_penalty_factor AS tw_fuel_pen,
               prov.is_available AS coating_avail,
               EXISTS { (s)-[:HAS_EQUIPMENT]->(:Equipment {equipment_id: "EQ_SEASTONE_01"}) } AS has_seastone
        """
    ).records[0].data()

    ok = (
        nodes == 40
        and rels == 80
        and state["banned_cnt"] == 3
        and abs(state["tw_fuel_pen"] - 1.05) < 1e-6
        and state["coating_avail"] is True
        and state["has_seastone"] is False
    )
    print(f"\n{'#' * 114}")
    print(
        f"ROLLBACK AUDIT -> Nodes: {nodes}/40 | Rels: {rels}/80 | "
        f"Status: {'CLEAN RESTORE CONFIRMED' if ok else 'CHECK STATE MISMATCH'}"
    )
    print(f"{'#' * 114}")


if __name__ == "__main__":
    results = []
    with GraphDatabase.driver(URI, auth=AUTH) as driver:
        driver.verify_connectivity()
        for sc in SCENARIOS:
            print(f"Simulating [{sc['name']}]...")
            try:
                if sc["apply"]:
                    driver.execute_query(sc["apply"])
                results.append(evaluate_current_graph_state(driver, sc["name"]))
            finally:
                if sc["rollback"]:
                    driver.execute_query(sc["rollback"])

        print_results_table(
            "PROFILE A: MIN-TIME SINGLE-TANK ADAPTATION (<= 12,000 Cola, No Refueling)",
            results,
            "min_time",
        )
        print_results_table(
            "PROFILE B: MIN-FUEL ECO ADAPTATION (Variable Speed + Optional Refueling)",
            results,
            "min_fuel",
        )
        chart_path = plot_disruption_summary(results)
        print(f"\nSaved disruption comparison chart -> {chart_path}")
        verify_clean_rollback(driver)




validate_graph.py :

import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

# Mode definitions:
# - "HARD_ERROR": 0 rows required to pass
# - "CONSISTENCY": prints full verification table; fails if any status != "CONSISTENT"
# - "EPISTEMIC_GAP": surfaces incomplete domain knowledge for transparency (non-blocking)
CHECKS = [
    (
        "V1a: Dangling Legs (Missing Origin or Destination Port)",
        "EPISTEMIC_GAP",
        """
        MATCH (l:Leg)
        OPTIONAL MATCH (l)-[:DEPARTS_FROM]->(orig:Port)
        OPTIONAL MATCH (l)-[:ARRIVES_AT]->(dest:Port)
        WITH l, orig, dest
        WHERE orig IS NULL OR dest IS NULL
        RETURN l.leg_id AS leg_id,
               l.name AS leg_name,
               coalesce(orig.name, "MISSING_ORIGIN") AS origin_port,
               coalesce(dest.name, "MISSING_DESTINATION") AS destination_port,
               "GAP_INCOMPLETE_LEG" AS status
        ORDER BY leg_id
        """,
    ),
    (
        "V1b: Route Sequence Continuity (Leg[i] Arrival == Leg[i+1] Departure)",
        "HARD_ERROR",
        """
        MATCH (rt:Route)-[r1:CONTAINS_LEG]->(l1:Leg)-[:ARRIVES_AT]->(p_end:Port)
        MATCH (rt)-[r2:CONTAINS_LEG]->(l2:Leg)-[:DEPARTS_FROM]->(p_start:Port)
        WHERE r2.sequence_order = r1.sequence_order + 1
          AND p_end <> p_start
        RETURN rt.route_id AS route_id,
               r1.sequence_order AS seq_from,
               l1.name AS leg_1,
               p_end.name AS arrives_at,
               l2.name AS leg_2,
               p_start.name AS departs_from,
               "ERROR_BROKEN_CHAIN" AS status
        """,
    ),
    (
        "V2: Derived Route Distance Consistency (Stored vs. Sum of Legs)",
        "CONSISTENCY",
        """
        MATCH (rt:Route)-[:CONTAINS_LEG]->(l:Leg)
        WITH rt, sum(l.distance) AS computed_nm
        RETURN rt.route_id AS route_id,
               rt.total_distance AS stored_nm,
               round(computed_nm, 2) AS sum_legs_nm,
               round(rt.total_distance - computed_nm, 2) AS drift_nm,
               CASE
                   WHEN abs(rt.total_distance - computed_nm) < 0.01 THEN "CONSISTENT"
                   ELSE "ERROR_DRIFT"
               END AS status
        ORDER BY route_id
        """,
    ),
    (
        "V3: Physics & Operations Research Parameter Range Sanity",
        "HARD_ERROR",
        """
        MATCH (s:Ship)
        WHERE s.draft <= 0 OR s.cruising_speed > s.max_speed OR s.fuel_capacity <= 0 OR s.fuel_consumption_rate <= 0
        RETURN "Ship" AS entity, s.ship_id AS id, "Invalid speed, draft, or fuel parameter" AS issue
        UNION ALL
        MATCH (l:Leg)
        WHERE l.distance <= 0 OR l.base_travel_hours <= 0
        RETURN "Leg" AS entity, l.leg_id AS id, "Non-positive distance or travel time" AS issue
        UNION ALL
        MATCH (l:Leg)-[cr:CROSSES]->(z:WeatherZone)
        WHERE cr.exposure_ratio <= 0 OR cr.exposure_ratio > 1.0
        RETURN "CROSSES" AS entity, l.leg_id + "->" + z.zone_id AS id, "Exposure ratio outside (0, 1]" AS issue
        UNION ALL
        MATCH (z:WeatherZone)
        WHERE z.fuel_penalty_factor < 1.0 OR z.comfort_penalty_factor < 1.0
        RETURN "WeatherZone" AS entity, z.zone_id AS id, "Penalty factor below 1.0" AS issue
        UNION ALL
        MATCH (reg:Regulation)
        WHERE (reg.is_hard_constraint = false AND reg.penalty_cost <= 0)
           OR (reg.is_hard_constraint = true AND reg.penalty_cost > 0)
        RETURN "Regulation" AS entity, reg.regulation_id AS id, "Hard/soft constraint penalty mismatch" AS issue
        """,
    ),
    (
        "V4: Epistemic Completeness (Unmapped Weather Zones & Hazards)",
        "EPISTEMIC_GAP",
        """
        MATCH (l:Leg)
        WHERE NOT EXISTS { (l)-[:CROSSES]->(:WeatherZone) }
        RETURN "Leg" AS entity, l.leg_id AS id, l.name AS name,
               "No WeatherZone mapped (defaults to 1.0x weather penalty)" AS gap_note
        UNION ALL
        MATCH (z:WeatherZone)
        WHERE NOT EXISTS { (:Leg)-[:CROSSES]->(z) }
        RETURN "WeatherZone" AS entity, z.zone_id AS id, z.name AS name,
               "Zone not traversed by any current Leg" AS gap_note
        UNION ALL
        MATCH (z:WeatherZone)
        WHERE NOT EXISTS { (z)-[:HAS_HAZARD]->(:NavigationHazard) }
        RETURN "WeatherZone" AS entity, z.zone_id AS id, z.name AS name,
               "No NavigationHazard linked to zone" AS gap_note
        """,
    ),
    (
        "V5: Normative Dead-End Audit (Hard Mandates Without Port Service)",
        "EPISTEMIC_GAP",
        """
        MATCH (reg:Regulation)-[:REQUIRES]->(eq:Equipment)
        WHERE reg.is_hard_constraint = true
          AND NOT EXISTS { (:Port)-[:PROVIDES {is_available: true}]->(:Service)-[:ENABLES]->(eq) }
        MATCH (reg)-[:APPLIES_TO]->(target)
        RETURN reg.regulation_id AS regulation_id,
               target.name AS restricted_target,
               eq.name AS unobtainable_equipment,
               "GAP_NO_PORT_SERVICE" AS status
        ORDER BY regulation_id
        """,
    ),
    (
        "V6: Provenance Hygiene Audit (Approved data_origin Values)",
        "HARD_ERROR",
        """
        MATCH (n)
        WHERE n.data_origin IS NULL
           OR NOT n.data_origin IN ["canonical", "simulated", "mixed", "derived", "unknown"]
        RETURN labels(n)[0] AS entity,
               coalesce(n.name, "UNNAMED") AS name,
               coalesce(n.data_origin, "NULL") AS data_origin
        """,
    ),
]


def print_table(keys: list[str], rows: list[dict]) -> None:
    str_rows = [[str(row[k]) for k in keys] for row in rows]
    widths = [max(len(k), *(len(r[i]) for r in str_rows)) for i, k in enumerate(keys)]
    header = " | ".join(k.ljust(widths[i]) for i, k in enumerate(keys))
    sep = "-+-".join("-" * w for w in widths)
    print(header)
    print(sep)
    for r in str_rows:
        print(" | ".join(r[i].ljust(widths[i]) for i, _ in enumerate(keys)))


hard_errors = 0
epistemic_gaps = 0

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    for title, mode, cypher in CHECKS:
        records, _, keys = driver.execute_query(cypher)
        rows = [r.data() for r in records]
        print(f"\n{'=' * 95}\n{title}\n{'=' * 95}")

        if mode == "HARD_ERROR":
            if not rows:
                print("  [PASS] 0 integrity violations detected.")
            else:
                hard_errors += len(rows)
                print(f"  [FAIL] {len(rows)} hard integrity violation(s) detected:")
                print_table(keys, rows)

        elif mode == "CONSISTENCY":
            print_table(keys, rows)
            drifts = [r for r in rows if r.get("status") != "CONSISTENT"]
            if not drifts:
                print("  [PASS] All derived route metrics match leg aggregations.")
            else:
                hard_errors += len(drifts)
                print(f"  [FAIL] {len(drifts)} derived metric drift(s) detected.")

        elif mode == "EPISTEMIC_GAP":
            if not rows:
                print("  [COMPLETE] 0 epistemic gaps detected.")
            else:
                epistemic_gaps += len(rows)
                print(f"  [DOCUMENTED GAP] {len(rows)} open-world gap(s) surfaced:")
                print_table(keys, rows)

print(f"\n{'#' * 95}")
print(f"VALIDATION SCORECARD -> Hard Integrity Errors: {hard_errors} | Documented Epistemic Gaps: {epistemic_gaps}")
print(f"OR INTEGRATION STATUS -> {'READY FOR PHASE 4' if hard_errors == 0 else 'BLOCKED - FIX HARD ERRORS FIRST'}")
print(f"{'#' * 95}")


verify_aura.py : 
import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

env_path = Path(__file__).with_name(".env")
load_dotenv(dotenv_path=env_path, override=True)

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME")
PASSWORD = os.getenv("NEO4J_PASSWORD")

print(f".env is a file: {env_path.is_file()} | Path: {env_path}")
print(f"NEO4J_URI loaded: {URI}")

if not URI or not PASSWORD:
    raise ValueError("Missing NEO4J_URI or NEO4J_PASSWORD inside .env file.")

with GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD)) as driver:
    driver.verify_connectivity()
    records, _, _ = driver.execute_query(
        'RETURN "Python -> Neo4j Aura Connected!" AS message, datetime() AS server_time'
    )
    print(records[0]["message"], "| Server time:", records[0]["server_time"])
