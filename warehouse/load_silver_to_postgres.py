"""Phase 5: load Spark's Silver-layer Parquet into Postgres's `raw` schema, so
dbt has real source tables to build Gold models on top of (the EL in ELT)."""
import logging
import os
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

SILVER_DIR = Path(os.getenv("SILVER_DATA_DIR", "data/silver"))

PG_HOST = os.getenv("PG_HOST", "localhost")
PG_PORT = os.getenv("PG_PORT", "5433")  # host-side port (see docker-compose.yml)
PG_DB = os.getenv("POSTGRES_DB", "gump")
PG_USER = os.getenv("POSTGRES_USER", "gump")
PG_PASSWORD = os.getenv("POSTGRES_PASSWORD", "gump")

# Silver subfolder -> raw table name
DATASETS = {
    "nyc_taxi": "raw_nyc_taxi",
    "nyc_311": "raw_nyc_311",
    "noaa_weather": "raw_noaa_weather",
    "taxi_zones": "raw_taxi_zones",
}


def get_engine():
    url = f"postgresql+psycopg2://{PG_USER}:{PG_PASSWORD}@{PG_HOST}:{PG_PORT}/{PG_DB}"
    return create_engine(url)


def load_table(engine, dataset: str, table: str):
    df = pd.read_parquet(SILVER_DIR / dataset)
    df.columns = [c.lower() for c in df.columns]
    logger.info("Loading %s: %d rows, %d columns -> raw.%s", dataset, len(df), len(df.columns), table)

    with engine.begin() as conn:
        df.to_sql(
            table,
            conn,
            schema="raw",
            if_exists="replace",
            index=False,
            # Postgres caps bind parameters at 65535 per statement; keep
            # rows_per_chunk * n_columns comfortably under that (taxi has 26
            # columns, so 50_000 would have blown past it by 20x).
            chunksize=2_000,
            method="multi",
        )
    logger.info("Loaded raw.%s", table)


def run():
    engine = get_engine()
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS raw")

    for dataset, table in DATASETS.items():
        load_table(engine, dataset, table)


if __name__ == "__main__":
    run()
