# Global Urban Mobility & Intelligence Platform

An end-to-end data engineering platform that ingests, processes, and analyzes real
public data about New York City's transportation, weather, and city services — built
to demonstrate production-style data engineering (not just a dashboard).

## Data sources (all real, public, non-synthetic)

| Source | Dataset | Update cadence |
|---|---|---|
| [NYC TLC](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) | Yellow/Green Taxi & FHV trip records (Parquet) | Monthly |
| [NOAA GHCN-Daily](https://www.ncei.noaa.gov/pub/data/ghcn/daily/) | Daily temperature, precipitation, snowfall | Daily |
| [NYC 311](https://data.cityofnewyork.us/resource/erm2-nwe9.json) | City service requests (noise, street condition, sanitation, etc.) | Daily |
| [NYC Taxi Zones](https://data.cityofnewyork.us/d/8meu-9t5y) | Zone ID → Borough/Zone name lookup | Static reference |

## Architecture (Medallion Lakehouse)

```
Sources (TLC / NOAA / 311 / Taxi Zones)
      -> Python ingestion
      -> LocalStack S3 (S3-compatible) — Bronze layer, raw as published
      -> Spark — cleaning/transformation -> Silver layer
      -> dbt + Postgres — Gold layer (analytics-ready models)
      -> Apache Superset — dashboards
```

Orchestrated by Airflow, containerized with Docker Compose.

> **Note on the data lake:** the plan originally called for MinIO, but MinIO
> stopped distributing free public Docker images in late 2025 (pulls now fail with
> "pull access denied" on both Docker Hub and Quay). This project uses
> [LocalStack](https://www.localstack.io/)'s S3 service instead — same S3 API,
> same bronze/silver/gold bucket layout, no registry login required.

## Why the plan was trimmed for local development

The original design assumed a 4 vCPU / 16 GB RAM / 200 GB VPS running the full stack
(Airflow + Spark + Kafka + Iceberg + dbt + ClickHouse + Superset + MinIO + Postgres)
concurrently. This machine has **8 GB RAM**, which can't run all of that at once
without constant OOM kills. See [docs/ROADMAP.md](docs/ROADMAP.md) for the phased,
locally-realistic build order — core stack first (ingestion, lake, orchestration,
Spark, Gold models), Kafka/Iceberg/ClickHouse later on a VPS or with scaled-down
Docker resource limits.

## Phase 1 + 2 — Ingestion & Data Lake (done)

Downloads one month of real NYC TLC taxi data, NOAA weather history for Central
Park station, NYC 311 service requests for the matching period, and the taxi zone
lookup table, then uploads them as-is into a LocalStack S3 bronze bucket.

### Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # adjust TAXI_MONTHS / date ranges if you want a different period

docker compose up -d           # starts Postgres + LocalStack (S3)
python run_ingestion.py        # downloads bronze data and uploads it to the lake
```

Browse the bucket: `aws --endpoint-url http://localhost:4566 s3 ls s3://bronze --recursive`

## Phase 3 — Airflow orchestration (done)

`dags/gump_bronze_ingestion.py` runs the same four extractors as parallel tasks,
then uploads to the lake - with real retries (3x, 2 min backoff), a monthly
schedule, and a UI, instead of one flat script.

```bash
docker compose up -d airflow      # starts on top of the already-running postgres/localstack
docker exec gump-airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Open http://localhost:8080 (user `admin`, password from the command above).

```bash
docker exec gump-airflow airflow dags trigger gump_bronze_ingestion   # run it manually
docker exec gump-airflow airflow dags list-runs -d gump_bronze_ingestion
```

Airflow reuses the same Postgres container (separate `airflow` database) and
reads/writes the same `data/bronze/` folder and `bronze` S3 bucket as
`run_ingestion.py` - both are interchangeable, idempotent entrypoints into the
same `ingestion/` package now.

## Phase 4 — Spark Bronze -> Silver (done)

Each job reads Bronze straight off the local `data/` mount (no Hadoop S3A/jar
juggling needed) and writes cleaned, partitioned Parquet to `data/silver/`:

- `transform_taxi.py` — dedupes trips, drops bad fares/distances and a handful
  of rows with corrupted vendor timestamps (some TLC rows claim pickups in
  2002/2009), joins in pickup/dropoff zone + borough names, partitions by
  `pickup_date`.
- `transform_weather.py` — pivots NOAA's long element-per-row format into one
  row per day (`tmax_c`, `tmin_c`, `precip_mm`, `snow_mm`).
- `transform_311.py` — dedupes by `unique_key`, types the timestamps, computes
  `resolution_hours`, partitions by `created_date_only`.
- `transform_taxi_zones.py` — tabular zone/borough lookup (geometry stays in bronze).

```bash
docker compose --profile batch run --rm spark \
  /opt/spark/bin/spark-submit --master "local[*]" --driver-memory 2g spark/transform_taxi_zones.py
# ...same for transform_weather.py, transform_311.py, transform_taxi.py

python run_silver_upload.py     # pushes data/silver/ to the `silver` S3 bucket
```

The `spark` service only runs on demand (Compose `profiles: ["batch"]`) - it
never starts with a plain `docker compose up`, since it's the heaviest
container and isn't needed between batch runs. Stop Airflow first
(`docker compose stop airflow`) before a Spark run on this machine if RAM gets
tight - see `docs/ROADMAP.md`.

## Phase 5 — Postgres warehouse & dbt Gold layer (done)

A `warehouse` job loads each Silver Parquet dataset into Postgres's `raw`
schema (the EL in ELT); dbt then builds a `staging` layer (typed/renamed
views on `raw`) and a `gold` layer of analytics tables on top:

- `dim_taxi_zones` — zone/borough dimension.
- `fct_hourly_taxi_demand` — trip counts/fares by pickup date, hour, borough, zone.
- `fct_daily_taxi_revenue` — daily trip count, revenue, avg fare/tip/distance/duration.
- `fct_weather_impact` — daily taxi demand joined to NOAA weather (tmax/tmin/precip/snow).
- `fct_311_borough_trends` — daily 311 request counts and avg resolution time by borough/complaint type.

16 dbt schema tests (`not_null`/`unique`) cover both layers. Both `warehouse`
and `dbt` run as on-demand containers on the Compose network (service names
`postgres`/`localstack`, not host-mapped ports) — on this machine, Colima's
host->VM port forwarding corrupts the Postgres SCRAM auth handshake for
Mac-side (non-containerized) clients, so any tool that needs Postgres runs
inside the Compose network instead.

```bash
docker compose --profile batch build warehouse dbt   # first time only
docker compose --profile batch run --rm warehouse python run_warehouse_load.py
docker compose --profile batch run --rm dbt run
docker compose --profile batch run --rm dbt test
```

## Phase 7 — Superset dashboards on the Gold layer (done)

Apache Superset runs as its own container (metadata in its own `superset`
Postgres database, same pattern as Airflow's). It connects to the `gold`
schema the same way `warehouse`/`dbt` do — over the Compose network via the
`postgres` service name — and ships with a provisioning script that builds
a tabbed, filterable dashboard from scratch through the REST API (no manual
click-through needed, though the UI works too).

**Overview tab** — 4 KPI tiles (total trips, total revenue, total 311
requests, avg resolution hours), a daily revenue line chart, and a GitHub-style
calendar heatmap of daily trip volume.

**Geography tab** — two real geospatial visualizations:
- **Taxi Demand by Zone** — a choropleth built from each taxi zone's actual
  polygon geometry (carried from bronze through Silver/Gold as GeoJSON),
  colored by trip count. This is the real TLC zone shape data, not dots.
- **311 Request Density** — a deck.gl hexbin heatmap over all ~283K
  geolocated 311 requests, aggregated into hexagonal bins client-side.

**Taxi Patterns tab** — demand by hour of day, and trips vs. NOAA max
temperature (does cold weather suppress ridership?).

**City Services (311) tab** — top complaint types and requests by borough.

A **Borough** filter and a **Date Range** filter sit in the native-filters
sidebar and cross-filter every chart on the dashboard.

```bash
docker compose up -d superset           # starts on http://localhost:8088 (admin/admin)
docker compose build superset           # first time only (adds psycopg2 to the base image)
source .venv/bin/activate && python3 superset/build_dashboard.py   # (re)builds the dashboard
```

The map charts render their data (polygons/hexagons) with no setup. For an
actual street-map background under them, add a free Mapbox token
(`MAPBOX_API_KEY` in `.env`, from https://account.mapbox.com/) and restart
Superset — optional, not required for the charts to work.

The script is idempotent — re-running it finds the existing database,
datasets, charts and dashboard by name and updates them in place instead of
duplicating them. Like `warehouse`/`dbt`, Superset talks to Postgres over
the Compose network, not the host-mapped port, for the same Colima
SCRAM-bug reason.

### Project layout

```
ingestion/        Phase 1 — data collectors (one module per source)
run_ingestion.py  Manual/ad-hoc entrypoint (same ingestion package Airflow uses)
dags/             Phase 3 — Airflow DAGs
spark/            Phase 4 — Bronze -> Silver transformation jobs
run_silver_upload.py  Pushes Spark's local Silver output to the S3 lake
warehouse/        Phase 5 — Silver -> Postgres `raw` schema loader
run_warehouse_load.py  Entrypoint for the warehouse loader
dbt/              Phase 5 — Postgres `raw` -> `staging` -> `gold` analytics models
superset/         Phase 7 — Superset config + dashboard provisioning script
docker-compose.yml  Postgres + LocalStack (S3) + Airflow + Spark + warehouse + dbt + Superset
docs/ROADMAP.md   Full phased plan
```
