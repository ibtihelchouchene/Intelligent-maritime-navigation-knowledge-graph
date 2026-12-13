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