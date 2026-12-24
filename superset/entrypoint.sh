#!/usr/bin/env bash
set -e

superset db upgrade

superset fab create-admin \
  --username "$SUPERSET_ADMIN_USER" \
  --firstname Superset \
  --lastname Admin \
  --email "$SUPERSET_ADMIN_EMAIL" \
  --password "$SUPERSET_ADMIN_PASSWORD" || true

superset init

exec /usr/bin/run-server.sh
