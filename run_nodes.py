import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

cypher_file = base_dir / "populate_nodes.cypher"
if not cypher_file.is_file():
    raise FileNotFoundError(f"Could not find {cypher_file}. Make sure you saved it!")

raw_text = cypher_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} MERGE statements from {cypher_file.name}...")

    created_total = 0
    for stmt in statements:
        _, summary, _ = driver.execute_query(stmt)
        created_total += summary.counters.nodes_created

    print(f"Nodes newly created in this run: {created_total}\n")

    # Verify node count by entity label
    records, _, _ = driver.execute_query(
        """
        MATCH (n)
        RETURN labels(n)[0] AS label, count(n) AS count
        ORDER BY label
        """
    )
    print("--- Node Counts by Entity Label ---")
    total_nodes = 0
    for row in records:
        print(f"  {row['label']}: {row['count']}")
        total_nodes += row["count"]
    print(f"  TOTAL NODES: {total_nodes}")

    # Verify provenance breakdown & confirm 0 relationships yet
    prov_records, _, _ = driver.execute_query(
        "MATCH (n) RETURN n.data_origin AS origin, count(n) AS count ORDER BY origin"
    )
    print("\n--- Data Provenance Breakdown ---")
    for row in prov_records:
        print(f"  {row['origin']}: {row['count']}")

    rel_records, _, _ = driver.execute_query("MATCH ()-[r]->() RETURN count(r) AS rels")
    print(f"\n--- Relationships Count: {rel_records[0]['rels']} (Expected: 0 before Step 9) ---")