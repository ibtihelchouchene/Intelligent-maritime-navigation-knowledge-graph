import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

cypher_file = base_dir / "populate_relationships.cypher"
if not cypher_file.is_file():
    raise FileNotFoundError(f"Could not find {cypher_file}. Make sure you saved it!")

raw_text = cypher_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} relationship MERGE statements from {cypher_file.name}...")

    created_rels = 0
    for stmt in statements:
        _, summary, _ = driver.execute_query(stmt)
        created_rels += summary.counters.relationships_created

    print(f"Relationships newly created in this run: {created_rels}\n")

    # Verify relationship counts by type
    rel_records, _, _ = driver.execute_query(
        """
        MATCH ()-[r]->()
        RETURN type(r) AS rel_type, count(r) AS count
        ORDER BY rel_type
        """
    )
    print("--- Relationship Counts by Type ---")
    total_rels = 0
    for row in rel_records:
        print(f"  {row['rel_type']}: {row['count']}")
        total_rels += row["count"]
    print(f"  TOTAL RELATIONSHIPS: {total_rels}")

    # Verify zero isolated nodes
    iso_records, _, _ = driver.execute_query(
        "MATCH (n) WHERE NOT (n)--() RETURN count(n) AS isolated_nodes"
    )
    print(f"\n--- Isolated Nodes: {iso_records[0]['isolated_nodes']} (Expected: 0) ---")