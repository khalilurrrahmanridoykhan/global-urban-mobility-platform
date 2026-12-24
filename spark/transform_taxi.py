"""Bronze -> Silver: NYC Yellow Taxi trips - cleaned and enriched with pickup/
dropoff zone + borough names.

The raw TLC files contain a small number of rows with corrupted vendor
timestamps (e.g. pickup dates in 2002, 2009 - decades before the file's own
month), so a plausible-date filter is needed on top of the usual distance/fare
checks."""
import os

from pyspark.sql import functions as F

from common import BRONZE_DIR, SILVER_DIR, get_spark

START_DATE = os.getenv("SERVICE_REQUEST_START_DATE", "2024-01-01")
END_DATE = os.getenv("SERVICE_REQUEST_END_DATE", "2024-02-01")


def run():
    spark = get_spark("transform_taxi")

    trips = spark.read.parquet(f"{BRONZE_DIR}/nyc_taxi/*.parquet")
    zones = spark.read.option("multiLine", True).json(f"{BRONZE_DIR}/taxi_zones/taxi_zones.json").select(
        F.col("locationid").cast("int").alias("location_id"),
        F.col("zone"),
        F.col("borough"),
    )

    cleaned = (
        trips.dropDuplicates()
        .filter(
            (F.col("trip_distance") > 0)
            & (F.col("fare_amount") >= 0)
            & (F.col("tpep_dropoff_datetime") > F.col("tpep_pickup_datetime"))
            & (F.col("tpep_pickup_datetime") >= F.lit(START_DATE))
            & (F.col("tpep_pickup_datetime") < F.lit(END_DATE))
        )
        .withColumn(
            "trip_duration_minutes",
            (F.unix_timestamp("tpep_dropoff_datetime") - F.unix_timestamp("tpep_pickup_datetime")) / 60,
        )
        .withColumn("pickup_date", F.to_date("tpep_pickup_datetime"))
        .withColumn("pickup_hour", F.hour("tpep_pickup_datetime"))
    )

    pickup_zones = zones.withColumnRenamed("zone", "pickup_zone").withColumnRenamed("borough", "pickup_borough")
    dropoff_zones = zones.withColumnRenamed("zone", "dropoff_zone").withColumnRenamed("borough", "dropoff_borough")

    enriched = (
        cleaned.join(
            pickup_zones, cleaned.PULocationID == pickup_zones.location_id, "left"
        ).drop("location_id")
        .join(dropoff_zones, cleaned.DOLocationID == dropoff_zones.location_id, "left")
        .drop("location_id")
    )

    enriched.write.mode("overwrite").partitionBy("pickup_date").parquet(f"{SILVER_DIR}/nyc_taxi")
    print(f"nyc_taxi silver rows: {enriched.count()}")
    spark.stop()


if __name__ == "__main__":
    run()
