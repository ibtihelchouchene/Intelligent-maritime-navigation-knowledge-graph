"""Run every dashboard query against your database (read-only):  python check_graph.py"""
import sys

from kg import queries as q
from kg.connection import GraphError, open_driver

EXPECTED = {"ships": 3, "ports": 5, "legs": 8, "regulations": 4, "weather_zones": 5}

try:
    with open_driver() as d:
        for name, n in q.overview_counts(d).items():
            want = EXPECTED.get(name)
            print(f"{name:20}{n:4}" + (f"   expected {want}" if want not in (None, n) else ""))
        ship_id = q.ships(d)[0]["ship_id"]
        route_id = q.routes(d)[0]["route_id"]
        checks = {
            "ship_equipment": q.ship_equipment(d, ship_id), "ports": q.ports(d), "legs": q.legs(d),
            "route_segments": q.route_segments(d, route_id), "regulations": q.regulations(d, ship_id),
            "weather_zones": q.weather_zones(d), "optimization_results": q.optimization_results(d),
        }
        for name, rows in checks.items():
            print(f"{name:22}{len(rows)} rows")
        q.engine_inputs(d, ship_id)
        print("All queries ran.")
except (GraphError, IndexError) as exc:
    sys.exit(f"ERROR: {exc if isinstance(exc, GraphError) else 'the graph has no ships or routes.'}")
