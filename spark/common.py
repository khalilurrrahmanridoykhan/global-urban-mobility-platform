"""Shared SparkSession helper for Phase 4 Bronze -> Silver jobs."""
import os

from pyspark.sql import SparkSession

BRONZE_DIR = os.getenv("RAW_DATA_DIR", "data/bronze")
SILVER_DIR = os.getenv("SILVER_DATA_DIR", "data/silver")


def get_spark(app_name: str) -> SparkSession:
    return (
        SparkSession.builder.appName(app_name)
        .master("local[*]")
        .config("spark.driver.memory", "2g")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )
