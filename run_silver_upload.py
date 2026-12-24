"""Phase 4 entrypoint: push Spark's Silver-layer Parquet output to the S3 lake.

Run after the Spark jobs under spark/ have written data/silver/ locally:
    docker compose --profile batch run --rm spark /opt/spark/bin/spark-submit \
        --master local[*] --driver-memory 2g spark/transform_taxi_zones.py
    ... (transform_taxi.py, transform_weather.py, transform_311.py)
    python run_silver_upload.py
"""
import logging

from ingestion import lake_upload

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

if __name__ == "__main__":
    lake_upload.run_silver()
