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