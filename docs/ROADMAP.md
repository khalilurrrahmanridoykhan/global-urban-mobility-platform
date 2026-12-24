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
| 5 | dbt + Postgres: Silver -> Gold analytics models, tests, docs | Done |
| 6 | Kafka + Spark Structured Streaming: historical trip replay demo | Next (needs more RAM or a VPS) |
| 7 | Apache Superset dashboards on Gold layer | Done |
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

## Known limitation: Colima host-port-forwarding bug (Postgres)

On this machine, connecting to the Postgres container from the Mac host via
its mapped port (`localhost:5433`) intermittently fails SCRAM authentication
("password authentication failed") even with correct credentials, while the
identical connection succeeds from *inside* the Colima VM
(`colima ssh -- docker run --network host ... psql ...`). This points to a bug
in Colima's `vz` driver host->VM TCP forwarding corrupting the SCRAM
handshake for host-originated connections specifically; `colima restart` did
not fix it. Workaround used throughout Phase 5: any tool that talks to
Postgres (`warehouse`, `dbt`) runs as a container on the same Docker Compose
network and connects via the service name (`postgres:5432`) instead of the
host-mapped port. Host-side `psql`/`dbt` clients outside Docker may still hit
this - prefer the containerized path on this machine.

## Resource notes

- Local dev machine: 8 vCPU / 8 GB RAM / ~49 GB free disk.
- Postgres + LocalStack together are capped at ~3 GB via `mem_limit` in `docker-compose.yml`.
- Start with a single taxi month (~50 MB Parquet) and a ~1 month 311 window, not the
  full historical archive — expand once the pipeline is proven.
- When Airflow is added (Phase 3), consider `LocalExecutor` with a lightweight
  Postgres backend rather than CeleryExecutor + Redis, to save RAM.
- Spark (Phase 4) should run in local/single-node mode (`local[*]` master), not a
  standalone cluster.
- Superset (Phase 7) adds another ~2 GB (`mem_limit`) on top of the always-on
  Postgres + LocalStack + Airflow trio (~5 GB). If RAM gets tight, stop Airflow
  (`docker compose stop airflow`) while using the dashboard, same as the Spark
  note above.
