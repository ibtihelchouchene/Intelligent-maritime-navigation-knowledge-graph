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