"""Download NYC Taxi Zones (lookup + boundary geometry) via the Socrata SODA API.

(The old CSV export URL for this dataset returns 410 Gone; the dataset's SODA
JSON endpoint is current and also includes each zone's multipolygon geometry,
which the flat CSV lookup never had.)
"""
import json
import logging
from pathlib import Path

import requests

from . import config
from .retry import with_retries

logger = logging.getLogger(__name__)

BASE_URL = "https://data.cityofnewyork.us/resource/8meu-9t5y.json"


@with_retries()
def _fetch_zones() -> list:
    headers = {"X-App-Token": config.SOCRATA_APP_TOKEN} if config.SOCRATA_APP_TOKEN else {}
    resp = requests.get(BASE_URL, params={"$limit": 500}, headers=headers, timeout=60)
    resp.raise_for_status()
    return resp.json()


def run():
    dest_dir = Path(config.RAW_DATA_DIR) / "taxi_zones"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / "taxi_zones.json"

    if dest_path.exists():
        logger.info("Already downloaded: %s", dest_path)
        return [dest_path]

    logger.info("Downloading %s", BASE_URL)
    rows = _fetch_zones()

    dest_path.write_text(json.dumps(rows))
    logger.info("Saved %s (%d zones)", dest_path, len(rows))
    return [dest_path]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
