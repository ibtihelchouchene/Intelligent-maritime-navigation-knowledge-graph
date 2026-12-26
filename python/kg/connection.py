"""Neo4j connection: settings from the environment, one driver, readable errors."""
import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase, RoutingControl
from neo4j.exceptions import AuthError, DriverError, Neo4jError, ServiceUnavailable

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
ERRORS = (Neo4jError, DriverError)


class GraphError(RuntimeError):
    """A database problem, with a message that is safe to show to users."""


def explain(exc: Exception) -> GraphError:
    if isinstance(exc, AuthError):
        return GraphError("Neo4j rejected the username or password. Check your .env file.")
    if isinstance(exc, ServiceUnavailable):
        return GraphError("Cannot reach Neo4j. Check NEO4J_URI and that the Aura instance is running.")
    return GraphError(f"Neo4j request failed: {getattr(exc, 'message', None) or exc}")


def open_driver():
    keys = ("NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD")
    missing = [k for k in keys if not os.getenv(k)]
    if missing:
        raise GraphError(f"Missing settings: {', '.join(missing)}. Add them to the .env file next to your scripts.")
    uri, user, password = (os.environ[k] for k in keys)
    try:
        driver = GraphDatabase.driver(uri, auth=(user, password))
        driver.verify_connectivity()
    except (*ERRORS, ValueError) as exc:
        raise explain(exc) from exc
    return driver


def read(driver, cypher: str, **params) -> list[dict]:
    """Run a parameterised query with read access. Node properties are flattened into each row."""
    try:
        records, _, _ = driver.execute_query(cypher, parameters_=params, routing_=RoutingControl.READ)
    except ERRORS as exc:
        raise explain(exc) from exc
    rows = [r.data() for r in records]
    return [{**row.pop("props", {}), **row} for row in rows]
