"""Retry helper for flaky public endpoints (NOAA/Socrata both occasionally reset
connections or time out under load)."""
import functools
import logging
import time

import requests

logger = logging.getLogger(__name__)


def with_retries(attempts: int = 5, backoff_seconds: int = 3):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exc = None
            for attempt in range(1, attempts + 1):
                try:
                    return func(*args, **kwargs)
                except requests.exceptions.RequestException as exc:
                    last_exc = exc
                    logger.warning(
                        "Attempt %d/%d failed for %s: %s", attempt, attempts, func.__name__, exc
                    )
                    if attempt < attempts:
                        time.sleep(backoff_seconds * attempt)
            raise last_exc

        return wrapper

    return decorator
