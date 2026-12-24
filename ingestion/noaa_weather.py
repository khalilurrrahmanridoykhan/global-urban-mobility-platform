"""Download NOAA GHCN-Daily full station history (bronze layer, unmodified).

Gzip-compressed CSV, no header row; columns are:
ID, DATE (YYYYMMDD), ELEMENT, VALUE, M-FLAG, Q-FLAG, S-FLAG, OBS-TIME
"""
import logging
from pathlib import Path

import requests

from . import config
from .retry import with_retries

logger = logging.getLogger(__name__)

BASE_URL = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_station"


@with_retries()
def _get(url: str) -> bytes:
    resp = requests.get(url, timeout=120)
    resp.raise_for_status()
    return resp.content


def download_station(station_id: str, dest_dir: Path) -> Path:
    filename = f"{station_id}.csv.gz"
    url = f"{BASE_URL}/{filename}"
    dest_path = dest_dir / filename
    dest_dir.mkdir(parents=True, exist_ok=True)

    if dest_path.exists():
        logger.info("Already downloaded: %s", dest_path)
        return dest_path

    logger.info("Downloading %s", url)
    dest_path.write_bytes(_get(url))
    logger.info("Saved %s (%.1f KB)", dest_path, dest_path.stat().st_size / 1e3)
    return dest_path


def run():
    dest_dir = Path(config.RAW_DATA_DIR) / "noaa_weather"
    return [download_station(config.NOAA_STATION_ID, dest_dir)]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
