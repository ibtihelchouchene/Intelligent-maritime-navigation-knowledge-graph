import os
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

env_path = Path(__file__).with_name(".env")
load_dotenv(dotenv_path=env_path, override=True)

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME")
PASSWORD = os.getenv("NEO4J_PASSWORD")

print(f".env is a file: {env_path.is_file()} | Path: {env_path}")
print(f"NEO4J_URI loaded: {URI}")

if not URI or not PASSWORD:
    raise ValueError("Missing NEO4J_URI or NEO4J_PASSWORD inside .env file.")

with GraphDatabase.driver(URI, auth=(USERNAME, PASSWORD)) as driver:
    driver.verify_connectivity()
    records, _, _ = driver.execute_query(
        'RETURN "Python -> Neo4j Aura Connected!" AS message, datetime() AS server_time'
    )
    print(records[0]["message"], "| Server time:", records[0]["server_time"])