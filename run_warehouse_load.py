"""Phase 5 entrypoint: load Spark's Silver Parquet output into Postgres's `raw`
schema, ready for dbt to build Gold models on top of."""
from warehouse import load_silver_to_postgres

if __name__ == "__main__":
    load_silver_to_postgres.run()
