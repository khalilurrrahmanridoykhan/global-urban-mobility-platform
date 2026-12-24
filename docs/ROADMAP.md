# Roadmap

Core stack first, on this machine (8 GB RAM); advanced tools (Kafka, Iceberg,
ClickHouse) added later, either on a rented VPS or with carefully capped Docker
resource limits once Phase 1-5 are solid.

| Phase | Deliverable | Status |
|---|---|---|
| 1 | Automated data downloader (TLC, NOAA, 311, Taxi Zones) | Done |
| 2 | MinIO S3-compatible data lake, Bronze layer | Done |
| 3 | Airflow DAGs: scheduled/idempotent ingestion with retries | Done |
| 4 | Spark: Bronze -> Silver cleaning & transformation | Done |
| 5 | dbt + Postgres: Silver -> Gold analytics models, tests, docs | Next |
| 6 | Kafka + Spark Structured Streaming: historical trip replay demo | Later (needs more RAM or a VPS) |
| 7 | Apache Superset dashboards on Gold layer | Planned |
| 8 | Docker Compose hardening, GitHub Actions CI/CD, monitoring, docs | Planned |

Iceberg and ClickHouse (originally Phase 5/7 in the full plan) are deferred until
the core pipeline works end-to-end — they're the heaviest containers and the least
essential for a first working portfolio demo.

## Resolved gotcha: the project folder's name

The project used to live in a folder with a space and an `&`
(`GlobalUrban Mobility&IntelligencePlatform`), which broke a pip-installed console
script's shebang line (e.g. `aws` from `awscli` failed with "bad interpreter" -
Python imports like `boto3` were unaffected, since they don't go through a shebang).
Renamed to `global-urban-mobility-platform` before making the repo public. Renaming
required: stopping all containers (`docker compose down`), moving the folder,
recreating `.venv` (venvs bake in absolute paths and aren't relocatable), and
recreating the Postgres/LocalStack named volumes (Compose derives their names from
the folder name) - bronze/silver data on local disk was untouched by the move, so
re-populating the lake was just `python run_ingestion.py && python run_silver_upload.py`,
not a redo of any download or Spark transformation.

## Resource notes

- Local dev machine: 8 vCPU / 8 GB RAM / ~49 GB free disk.
- Postgres + LocalStack together are capped at ~3 GB via `mem_limit` in `docker-compose.yml`.
- Start with a single taxi month (~50 MB Parquet) and a ~1 month 311 window, not the
  full historical archive — expand once the pipeline is proven.
- When Airflow is added (Phase 3), consider `LocalExecutor` with a lightweight
  Postgres backend rather than CeleryExecutor + Redis, to save RAM.
- Spark (Phase 4) should run in local/single-node mode (`local[*]` master), not a
  standalone cluster.
