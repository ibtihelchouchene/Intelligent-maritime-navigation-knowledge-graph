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