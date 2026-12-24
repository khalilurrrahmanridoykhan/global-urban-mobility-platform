"""Upload bronze-layer raw files from local disk into the S3 (LocalStack) data lake."""
import logging
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from . import config

logger = logging.getLogger(__name__)


def get_client():
    return boto3.client(
        "s3",
        endpoint_url=config.S3_ENDPOINT,
        aws_access_key_id=config.S3_ACCESS_KEY,
        aws_secret_access_key=config.S3_SECRET_KEY,
        region_name=config.S3_REGION,
    )


def ensure_bucket(client, bucket: str):
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        logger.info("Creating bucket %s", bucket)
        client.create_bucket(Bucket=bucket)


def upload_dir(local_dir: Path, bucket: str, base_dir: Path = None):
    base_dir = base_dir or local_dir
    client = get_client()
    ensure_bucket(client, bucket)

    for path in local_dir.rglob("*"):
        # Spark's local-filesystem writer drops .crc checksum sidecar files
        # alongside each part file; they're Hadoop-internal bookkeeping, not
        # lake data, so skip anything hidden.
        if path.is_file() and not path.name.startswith("."):
            key = str(path.relative_to(base_dir))
            logger.info("Uploading %s -> s3://%s/%s", path, bucket, key)
            client.upload_file(str(path), bucket, key)


def run():
    """Bronze layer (Phase 1/2): raw files as downloaded."""
    upload_dir(Path(config.RAW_DATA_DIR), config.BRONZE_BUCKET)


def run_silver():
    """Silver layer (Phase 4): Spark's cleaned Parquet output."""
    upload_dir(Path(config.SILVER_DATA_DIR), config.SILVER_BUCKET)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
