"""Read-only Cypher for the dashboard. The optimizers keep their own extraction queries."""
from optimize_voyage import fetch_network_facts, fetch_ship_context

from .connection import ERRORS, GraphError, explain, read

OPTIMIZED = "milp_optimized"  # route_type written by export_and_writeback.py


def overview_counts(driver) -> dict:
    return read(driver, """
        RETURN COUNT { MATCH (:Ship) } AS ships,
               COUNT { MATCH (:Port) } AS ports,
               COUNT { MATCH (:Leg) } AS legs,
               COUNT { MATCH (:Route) } AS routes,
               COUNT { MATCH (:Regulation) } AS regulations,
               COUNT { MATCH (:WeatherZone) } AS weather_zones,
               COUNT { MATCH (:WeatherZone)-[:HAS_HAZARD]->() } AS hazard_alerts,
               COUNT { MATCH (:Route {route_type: $kind}) } AS optimized_voyages
    """, kind=OPTIMIZED)[0]


def ships(driver, ship_id: str | None = None) -> list[dict]:
    return read(driver, """
        MATCH (s:Ship) WHERE $ship_id IS NULL OR s.ship_id = $ship_id
        RETURN properties(s) AS props ORDER BY s.name
    """, ship_id=ship_id)


def ship_equipment(driver, ship_id: str) -> list[dict]:
    return read(driver, """
        MATCH (:Ship {ship_id: $ship_id})-[he:HAS_EQUIPMENT]->(e:Equipment)
        RETURN e.name AS equipment, e.category AS category, he.operational_status AS status,
               [(e)-[m:MITIGATES]->(h) | h.name + ' (' + m.mitigation_level + ')'] AS mitigates
        ORDER BY equipment
    """, ship_id=ship_id)


def ports(driver, port_id: str | None = None) -> list[dict]:
    return read(driver, """
        MATCH (p:Port) WHERE $port_id IS NULL OR p.port_id = $port_id
        RETURN properties(p) AS props,
               [(p)-[r:PROVIDES]->(v:Service) | {service: v.name, fee: r.service_fee,
                 hours: r.duration_hours, available: r.is_available}] AS services
        ORDER BY p.name
    """, port_id=port_id)


def legs(driver, leg_ids: list[str] | None = None) -> list[dict]:
    return read(driver, """
        MATCH (l:Leg) WHERE $leg_ids IS NULL OR l.leg_id IN $leg_ids
        OPTIONAL MATCH (l)-[:DEPARTS_FROM]->(o:Port)
        OPTIONAL MATCH (l)-[:ARRIVES_AT]->(d:Port)
        RETURN properties(l) AS props, o.port_id AS orig_id, o.name AS origin,
               d.port_id AS dest_id, d.name AS destination,
               [(l)-[c:CROSSES]->(z:WeatherZone) | {zone_id: z.zone_id, zone: z.name,
                 exposure_ratio: c.exposure_ratio}] AS zones
        ORDER BY l.name
    """, leg_ids=leg_ids)


def routes(driver, route_type: str | None = None) -> list[dict]:
    return read(driver, """
        MATCH (rt:Route) WHERE $route_type IS NULL OR rt.route_type = $route_type
        OPTIONAL MATCH (rt)-[:DEPARTS_FROM]->(o:Port)
        OPTIONAL MATCH (rt)-[:ARRIVES_AT]->(d:Port)
        RETURN properties(rt) AS props, o.name AS origin, d.name AS destination
        ORDER BY rt.name
    """, route_type=route_type)


def route_segments(driver, route_id: str) -> list[dict]:
    return read(driver, """
        MATCH (:Route {route_id: $route_id})-[c:CONTAINS_LEG]->(l:Leg)
        OPTIONAL MATCH (l)-[:DEPARTS_FROM]->(o:Port)
        OPTIONAL MATCH (l)-[:ARRIVES_AT]->(d:Port)
        RETURN properties(l) AS props, c.sequence_order AS sequence,
               c['recommended_speed_kn'] AS recommended_speed_kn,
               o.name AS origin, d.name AS destination
        ORDER BY sequence
    """, route_id=route_id)


def regulations(driver, ship_id: str | None = None) -> list[dict]:
    """All regulations. With a ship_id, also that ship's SUBJECT_TO and exemption status."""
    return read(driver, """
        MATCH (r:Regulation)
        OPTIONAL MATCH (:Ship {ship_id: $ship_id})-[sub:SUBJECT_TO]->(r)
        RETURN properties(r) AS props, sub IS NOT NULL AS subject, sub.exemption_status AS exempt,
               [(r)-[:APPLIES_TO]->(t) | {name: t.name, kind: labels(t)[0]}] AS applies_to,
               [(r)-[:REQUIRES]->(e:Equipment) | e.name] AS requires
        ORDER BY r.name
    """, ship_id=ship_id)


def weather_zones(driver, leg_ids: list[str] | None = None) -> list[dict]:
    return read(driver, """
        MATCH (z:WeatherZone)
        WHERE $leg_ids IS NULL OR EXISTS { MATCH (l:Leg)-[:CROSSES]->(z) WHERE l.leg_id IN $leg_ids }
        RETURN properties(z) AS props,
               [(z)-[r:HAS_HAZARD]->(h) | {hazard: h.name, severity: r.local_severity,
                 base_risk: h.base_risk_score, risk_multiplier: r.risk_multiplier}] AS hazards,
               [(l:Leg)-[c:CROSSES]->(z) | {leg_id: l.leg_id, leg: l.name,
                 exposure_ratio: c.exposure_ratio}] AS legs
        ORDER BY z.name
    """, leg_ids=leg_ids)


def optimization_results(driver) -> list[dict]:
    """Voyages written back to the graph, each with its ordered legs."""
    results = routes(driver, OPTIMIZED)
    for result in results:
        result["legs"] = route_segments(driver, result["route_id"])
    return results


def engine_inputs(driver, ship_id: str) -> tuple[dict, dict]:
    """(ship, network) exactly as the existing optimizers expect them."""
    try:
        return fetch_ship_context(driver, ship_id), fetch_network_facts(driver)
    except IndexError as exc:
        raise GraphError(f"No ship with id {ship_id}.") from exc
    except ERRORS as exc:
        raise explain(exc) from exc
