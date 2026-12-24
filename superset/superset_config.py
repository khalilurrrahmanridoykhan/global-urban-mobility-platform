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
