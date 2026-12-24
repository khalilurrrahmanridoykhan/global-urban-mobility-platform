"""Bronze -> Silver: NOAA GHCN-Daily weather, pivoted from long (one row per
element-day) to wide (one row per day: tmax_c, tmin_c, precip_mm, snow_mm),
scoped to the same date window as the taxi/311 data for correlation."""
import os

from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

from common import BRONZE_DIR, SILVER_DIR, get_spark

START_DATE = os.getenv("SERVICE_REQUEST_START_DATE", "2024-01-01")
END_DATE = os.getenv("SERVICE_REQUEST_END_DATE", "2024-02-01")

SCHEMA = StructType(
    [
        StructField("station_id", StringType()),
        StructField("date_raw", StringType()),
        StructField("element", StringType()),
        StructField("value", StringType()),
        StructField("m_flag", StringType()),
        StructField("q_flag", StringType()),
        StructField("s_flag", StringType()),
        StructField("obs_time", StringType()),
    ]
)


def run():
    spark = get_spark("transform_weather")

    raw = spark.read.schema(SCHEMA).csv(f"{BRONZE_DIR}/noaa_weather/*.csv.gz")

    scoped = (
        raw.withColumn("date", F.to_date("date_raw", "yyyyMMdd"))
        .filter((F.col("date") >= START_DATE) & (F.col("date") < END_DATE))
        .withColumn("value", F.col("value").cast("double"))
        .filter(F.col("element").isin("TMAX", "TMIN", "PRCP", "SNOW"))
    )

    wide = (
        scoped.groupBy("station_id", "date")
        .pivot("element", ["TMAX", "TMIN", "PRCP", "SNOW"])
        .agg(F.first("value"))
        .withColumn("tmax_c", F.col("TMAX") / 10)
        .withColumn("tmin_c", F.col("TMIN") / 10)
        .withColumn("precip_mm", F.col("PRCP") / 10)
        .withColumn("snow_mm", F.col("SNOW") / 10)
        .drop("TMAX", "TMIN", "PRCP", "SNOW")
    )

    wide.write.mode("overwrite").parquet(f"{SILVER_DIR}/noaa_weather")
    print(f"noaa_weather silver rows: {wide.count()}")
    spark.stop()


if __name__ == "__main__":
    run()
