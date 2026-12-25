import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]

SQLALCHEMY_DATABASE_URI = (
    f"postgresql+psycopg2://{os.environ.get('POSTGRES_USER', 'gump')}:"
    f"{os.environ.get('POSTGRES_PASSWORD', 'gump')}@"
    f"{os.environ.get('PG_HOST', 'postgres')}:"
    f"{os.environ.get('PG_PORT', '5432')}/superset"
)

FEATURE_FLAGS = {
    "DASHBOARD_NATIVE_FILTERS": True,
}

# Optional: without this, the deck.gl map charts (Phase 7's zone/hex maps)
# still render their data layers fine, just without Mapbox's street-map
# tiles underneath. Get a free token at https://account.mapbox.com/ and set
# MAPBOX_API_KEY in .env if you want the basemap.
MAPBOX_API_KEY = os.environ.get("MAPBOX_API_KEY", "")

# The base image sets SUPERSET_ENV=production, which auto-enables Superset's
# built-in API rate limiter with its default in-memory storage backend. That
# backend has a real concurrency bug (a shared threading.Timer gets .start()
# called on it twice -> "RuntimeError: threads can only be started once"),
# which fires whenever a dashboard's charts all load in parallel - surfacing
# to users as a random chart failing with a generic "DB engine Error" that
# has nothing to do with the database. Rate limiting protects a public,
# multi-tenant deployment; it serves no purpose for this single-user local
# instance, so it's simplest to turn it off rather than add Redis just to
# give the limiter a working storage backend.
RATELIMIT_ENABLED = False
