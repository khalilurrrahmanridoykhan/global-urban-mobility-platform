"""Download NYC 311 Service Requests via the Socrata SODA API (bronze layer)."""
import json
import logging
from pathlib import Path

import requests

from . import config
from .retry import with_retries

logger = logging.getLogger(__name__)

BASE_URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
PAGE_SIZE = 50000


@with_retries()
def fetch_page(start_date: str, end_date: str, offset: int) -> list:
    params = {
        "$limit": PAGE_SIZE,
        "$offset": offset,
        "$where": f"created_date >= '{start_date}' AND created_date < '{end_date}'",
        "$order": "created_date",
    }
    headers = {"X-App-Token": config.SOCRATA_APP_TOKEN} if config.SOCRATA_APP_TOKEN else {}

    resp = requests.get(BASE_URL, params=params, headers=headers, timeout=120)
    resp.raise_for_status()
    return resp.json()


def run():
    dest_dir = Path(config.RAW_DATA_DIR) / "nyc_311"
    dest_dir.mkdir(parents=True, exist_ok=True)

    start = config.SERVICE_REQUEST_START_DATE
    end = config.SERVICE_REQUEST_END_DATE
    # newline-delimited JSON: streams to disk page by page instead of holding
    # the whole result set in memory, and avoids one huge multipart S3 object.
    dest_path = dest_dir / f"311_{start}_to_{end}.ndjson"

    if dest_path.exists():
        logger.info("Already downloaded: %s", dest_path)
        return [dest_path]

    row_count = 0
    offset = 0
    tmp_path = dest_path.with_suffix(".ndjson.tmp")
    with open(tmp_path, "w") as f:
        while True:
            logger.info("Fetching 311 rows offset=%d", offset)
            page = fetch_page(start, end, offset)
            if not page:
                break
            for row in page:
                f.write(json.dumps(row))
                f.write("\n")
            row_count += len(page)
            offset += PAGE_SIZE
            if len(page) < PAGE_SIZE:
                break
    tmp_path.rename(dest_path)

    logger.info("Saved %s (%d rows)", dest_path, row_count)
    return [dest_path]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
