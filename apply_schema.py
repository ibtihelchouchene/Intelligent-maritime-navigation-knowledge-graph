import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

# 1. Load AuraDB credentials from .env in the same folder
base_dir = Path(__file__).parent
load_dotenv(dotenv_path=base_dir / ".env", override=True)

URI = os.getenv("NEO4J_URI")
AUTH = (os.getenv("NEO4J_USERNAME"), os.getenv("NEO4J_PASSWORD"))

# 2. Read schema_setup.cypher and split into individual Cypher statements
schema_file = base_dir / "schema_setup.cypher"
if not schema_file.is_file():
    raise FileNotFoundError(f"Could not find {schema_file}. Make sure you saved it!")

raw_text = schema_file.read_text(encoding="utf-8")
clean_lines = [line for line in raw_text.splitlines() if not line.strip().startswith("//")]
statements = [stmt.strip() for stmt in "\n".join(clean_lines).split(";") if stmt.strip()]

# 3. Execute all statements against Neo4j Aura and verify counts
with GraphDatabase.driver(URI, auth=AUTH) as driver:
    driver.verify_connectivity()
    print(f"Executing {len(statements)} schema statements from {schema_file.name}...")

    for i, stmt in enumerate(statements, start=1):
        driver.execute_query(stmt)

    # Verify constraints grouped by type
    c_records, _, _ = driver.execute_query(
        "SHOW CONSTRAINTS YIELD name, type RETURN type, count(name) AS count ORDER BY type"
    )
    print("\n--- Active Constraints ---")
    total_constraints = 0
    for row in c_records:
        print(f"  {row['type']}: {row['count']}")
        total_constraints += row["count"]
    print(f"  TOTAL CONSTRAINTS: {total_constraints}")

    # Verify non-lookup indexes
    i_records, _, _ = driver.execute_query(
        "SHOW INDEXES YIELD name, type, state WHERE type <> 'LOOKUP' RETURN state, count(name) AS count"
    )
    print("\n--- Active Indexes (Non-Lookup) ---")
    for row in i_records:
        print(f"  State={row['state']}: {row['count']}")