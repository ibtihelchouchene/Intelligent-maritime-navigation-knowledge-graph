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