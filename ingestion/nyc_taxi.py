"""Download NYC TLC monthly trip-record Parquet files (bronze layer, unmodified)."""
import logging
from pathlib import Path

import requests

from . import config
from .retry import with_retries

logger = logging.getLogger(__name__)

BASE_URL = "https://d37ci6vzurychx.cloudfront.net/trip-data"


@with_retries()
def _stream_to_file(url: str, dest_path: Path) -> None:
    with requests.get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                f.write(chunk)


def download_month(color: str, year_month: str, dest_dir: Path) -> Path:
    filename = f"{color}_tripdata_{year_month}.parquet"
    url = f"{BASE_URL}/{filename}"
    dest_path = dest_dir / filename
    dest_dir.mkdir(parents=True, exist_ok=True)

    if dest_path.exists():
        logger.info("Already downloaded: %s", dest_path)
        return dest_path

    logger.info("Downloading %s", url)
    _stream_to_file(url, dest_path)
    logger.info("Saved %s (%.1f MB)", dest_path, dest_path.stat().st_size / 1e6)
    return dest_path


def run():
    dest_dir = Path(config.RAW_DATA_DIR) / "nyc_taxi"
    paths = []
    for color in config.TAXI_COLORS:
        for year_month in config.TAXI_MONTHS:
            paths.append(download_month(color, year_month, dest_dir))
    return paths


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
