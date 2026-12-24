"""Bronze -> Silver: NYC 311 service requests - deduplicated by unique_key,
with real timestamp types and a computed resolution time."""
from pyspark.sql import functions as F

from common import BRONZE_DIR, SILVER_DIR, get_spark


def run():
    spark = get_spark("transform_311")

    raw = spark.read.json(f"{BRONZE_DIR}/nyc_311/*.ndjson")

    cleaned = (
        raw.dropDuplicates(["unique_key"])
        .withColumn("created_date", F.to_timestamp("created_date"))
        .withColumn("closed_date", F.to_timestamp("closed_date"))
        .withColumn("created_date_only", F.to_date("created_date"))
        .withColumn(
            "resolution_hours",
            (F.col("closed_date").cast("long") - F.col("created_date").cast("long")) / 3600,
        )
    )

    wanted_cols = [
        "unique_key",
        "created_date",
        "closed_date",
        "created_date_only",
        "resolution_hours",
        "agency",
        "complaint_type",
        "descriptor",
        "borough",
        "latitude",
        "longitude",
    ]
    silver = cleaned.select([c for c in wanted_cols if c in cleaned.columns])

    silver.write.mode("overwrite").partitionBy("created_date_only").parquet(f"{SILVER_DIR}/nyc_311")
    print(f"nyc_311 silver rows: {silver.count()}")
    spark.stop()


if __name__ == "__main__":
    run()
