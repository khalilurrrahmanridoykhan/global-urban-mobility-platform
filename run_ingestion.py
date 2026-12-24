"""Phase 1+2 entrypoint: download all bronze datasets, then push them to the MinIO lake."""
import logging

from ingestion import lake_upload, noaa_weather, nyc_311, nyc_taxi, taxi_zones

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def main():
    nyc_taxi.run()
    noaa_weather.run()
    nyc_311.run()
    taxi_zones.run()
    lake_upload.run()


if __name__ == "__main__":
    main()
