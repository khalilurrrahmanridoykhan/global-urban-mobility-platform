"""Phase 3: orchestrates the Phase 1 ingestion scripts as a real Airflow DAG
(replaces run_ingestion.py for scheduled/production use; the script still works
standalone for quick manual runs)."""
import sys
from datetime import datetime, timedelta

from airflow.sdk import dag, task

# The ingestion package lives at the project root, mounted read-only into the
# container; add it to the path so DAG tasks can import it directly.
sys.path.insert(0, "/opt/airflow/project")

default_args = {
    "owner": "gump",
    "retries": 3,
    "retry_delay": timedelta(minutes=2),
}


@dag(
    dag_id="gump_bronze_ingestion",
    description="Download NYC Taxi, NOAA weather, NYC 311, and Taxi Zones into the bronze S3 lake",
    schedule="@monthly",
    start_date=datetime(2024, 1, 1),
    catchup=False,
    default_args=default_args,
    tags=["gump", "bronze", "ingestion"],
)
def gump_bronze_ingestion():
    @task
    def extract_taxi():
        from ingestion import nyc_taxi

        return [str(p) for p in nyc_taxi.run()]

    @task
    def extract_weather():
        from ingestion import noaa_weather

        return [str(p) for p in noaa_weather.run()]

    @task
    def extract_311():
        from ingestion import nyc_311

        return [str(p) for p in nyc_311.run()]

    @task
    def extract_taxi_zones():
        from ingestion import taxi_zones

        return [str(p) for p in taxi_zones.run()]

    @task
    def upload_to_lake(*_upstream_results):
        from ingestion import lake_upload

        lake_upload.run()

    upload_to_lake(
        extract_taxi(),
        extract_weather(),
        extract_311(),
        extract_taxi_zones(),
    )


gump_bronze_ingestion()
