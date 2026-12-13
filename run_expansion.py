import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

cypher_file = base_dir / "expand_or_network.cypher"
if not cypher_file.is_file():
    raise FileNotFoundError(f"Could not find {cypher_file}.")

raw_text = cypher_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} expansion statements from {cypher_file.name}...")

    new_nodes = 0
    new_rels = 0
    for stmt in statements:
        _, summary, _ = driver.execute_query(stmt)
        new_nodes += summary.counters.nodes_created
        new_rels += summary.counters.relationships_created

    print(f"Newly created -> Nodes: {new_nodes} | Relationships: {new_rels}")

    total_nodes = driver.execute_query("MATCH (n) RETURN count(n) AS c")[0][0]["c"]
    total_rels = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS c")[0][0]["c"]
    print(f"Graph Totals  -> Nodes: {total_nodes} (Expected: 38) | Relationships: {total_rels} (Expected: 70)")