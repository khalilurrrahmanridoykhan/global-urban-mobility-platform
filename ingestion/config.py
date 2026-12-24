import os

from dotenv import load_dotenv

load_dotenv()

TAXI_MONTHS = [m.strip() for m in os.getenv("TAXI_MONTHS", "2024-01").split(",")]
TAXI_COLORS = [c.strip() for c in os.getenv("TAXI_COLORS", "yellow").split(",")]

NOAA_STATION_ID = os.getenv("NOAA_STATION_ID", "USW00094728")  # Central Park, NY

SOCRATA_APP_TOKEN = os.getenv("SOCRATA_APP_TOKEN", "")
SERVICE_REQUEST_START_DATE = os.getenv("SERVICE_REQUEST_START_DATE", "2024-01-01")
SERVICE_REQUEST_END_DATE = os.getenv("SERVICE_REQUEST_END_DATE", "2024-02-01")

RAW_DATA_DIR = os.getenv("RAW_DATA_DIR", "data/bronze")

S3_ENDPOINT = os.getenv("S3_ENDPOINT", "http://localhost:4566")  # LocalStack
S3_ACCESS_KEY = os.getenv("S3_ACCESS_KEY", "test")
S3_SECRET_KEY = os.getenv("S3_SECRET_KEY", "test")
S3_REGION = os.getenv("S3_REGION", "us-east-1")
BRONZE_BUCKET = os.getenv("BRONZE_BUCKET", "bronze")
SILVER_BUCKET = os.getenv("SILVER_BUCKET", "silver")
SILVER_DATA_DIR = os.getenv("SILVER_DATA_DIR", "data/silver")
