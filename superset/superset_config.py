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
