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