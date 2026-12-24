"""Bronze -> Silver: NYC Taxi Zone lookup, including each zone's polygon
geometry (kept as a GeoJSON string column) for Phase 7's zone-level map."""
from pyspark.sql import functions as F

from common import BRONZE_DIR, SILVER_DIR, get_spark


def run():
    spark = get_spark("transform_taxi_zones")

    raw = spark.read.option("multiLine", True).json(f"{BRONZE_DIR}/taxi_zones/taxi_zones.json")
    silver = raw.select(
        F.col("locationid").cast("int").alias("location_id"),
        F.col("zone"),
        F.col("borough"),
        F.to_json(F.col("the_geom")).alias("the_geom_json"),
    ).dropDuplicates(["location_id"])

    silver.write.mode("overwrite").parquet(f"{SILVER_DIR}/taxi_zones")
    print(f"taxi_zones silver rows: {silver.count()}")
    spark.stop()


if __name__ == "__main__":
    run()
