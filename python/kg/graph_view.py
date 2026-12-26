"""Read-only queries behind the dual map: graph elements for the knowledge-graph panel, live entity details."""
from .connection import read

LABELS = ["Ship", "Port", "Route", "Leg", "Regulation", "WeatherZone"]
KEY = "coalesce({v}.ship_id, {v}.port_id, {v}.route_id, {v}.leg_id, {v}.regulation_id, {v}.zone_id)"


def graph_elements(driver) -> tuple[list[dict], list[dict]]:
    nodes = read(driver, f"MATCH (n) WHERE any(l IN labels(n) WHERE l IN $labels) RETURN {KEY.format(v='n')} AS id, "
                         "[l IN labels(n) WHERE l IN $labels][0] AS kind, properties(n) AS props", labels=LABELS)
    edges = read(driver, "MATCH (a)-[r]->(b) WHERE any(l IN labels(a) WHERE l IN $labels) "
                         "AND any(l IN labels(b) WHERE l IN $labels) "
                         f"RETURN {KEY.format(v='a')} AS src, {KEY.format(v='b')} AS dst, type(r) AS type", labels=LABELS)
    return [n for n in nodes if n["id"]], [e for e in edges if e["src"] and e["dst"]]


def entity_details(driver, entity_id: str) -> dict | None:
    rows = read(driver, f"MATCH (n) WHERE {KEY.format(v='n')} = $id RETURN labels(n)[0] AS kind, properties(n) AS props, "
                        "[(n)-[r]-(m) | {type: type(r), direction: CASE WHEN startNode(r) = n THEN 'out' ELSE 'in' END, "
                        "other: coalesce(m.name, ''), kind: labels(m)[0]}] AS relations", id=entity_id)
    return rows[0] if rows else None
