"""One-off script: registers the Gold-layer Postgres connection + datasets,
builds a handful of charts, and assembles them into a dashboard via the
Superset REST API. Not part of the running stack - run manually once after
`docker compose up -d superset` to (re)provision the demo dashboard:

    source .venv/bin/activate && python3 superset/build_dashboard.py
"""
import json
import os

import requests

BASE = os.getenv("SUPERSET_URL", "http://localhost:8088")
USER = os.getenv("SUPERSET_ADMIN_USER", "admin")
PASSWORD = os.getenv("SUPERSET_ADMIN_PASSWORD", "admin")

session = requests.Session()


def login():
    resp = session.post(
        f"{BASE}/api/v1/security/login",
        json={"username": USER, "password": PASSWORD, "provider": "db", "refresh": True},
    )
    resp.raise_for_status()
    token = resp.json()["access_token"]
    session.headers.update({"Authorization": f"Bearer {token}"})

    csrf = session.get(f"{BASE}/api/v1/security/csrf_token/")
    csrf.raise_for_status()
    session.headers.update(
        {"X-CSRFToken": csrf.json()["result"], "Referer": BASE + "/"}
    )


def get_or_create_database():
    resp = session.get(f"{BASE}/api/v1/database/", params={"q": "(filters:!((col:database_name,opr:eq,value:gump_gold)))"})
    resp.raise_for_status()
    results = resp.json()["result"]
    if results:
        return results[0]["id"]

    resp = session.post(
        f"{BASE}/api/v1/database/",
        json={
            "database_name": "gump_gold",
            "sqlalchemy_uri": "postgresql+psycopg2://gump:gump@postgres:5432/gump",
            "expose_in_sqllab": True,
        },
    )
    resp.raise_for_status()
    return resp.json()["id"]


def get_or_create_dataset(database_id: int, table_name: str) -> int:
    resp = session.get(
        f"{BASE}/api/v1/dataset/",
        params={"q": f"(filters:!((col:table_name,opr:eq,value:{table_name})))"},
    )
    resp.raise_for_status()
    results = resp.json()["result"]
    if results:
        return results[0]["id"]

    resp = session.post(
        f"{BASE}/api/v1/dataset/",
        json={"database": database_id, "schema": "gold", "table_name": table_name},
    )
    resp.raise_for_status()
    return resp.json()["id"]


def metric(column: str, aggregate: str = "SUM", label: str | None = None) -> dict:
    return {
        "expressionType": "SIMPLE",
        "column": {"column_name": column},
        "aggregate": aggregate,
        "label": label or f"{aggregate}({column})",
    }


def verify_chart_data(datasource_id: int, queries: list[dict]):
    resp = session.post(
        f"{BASE}/api/v1/chart/data",
        json={"datasource": {"id": datasource_id, "type": "table"}, "force": False,
              "queries": queries, "result_format": "json", "result_type": "full"},
    )
    resp.raise_for_status()
    result = resp.json()["result"][0]
    if result.get("status") != "success":
        raise RuntimeError(f"Chart data query failed: {result.get('error')}")
    print(f"  verified: {result['rowcount']} rows")


def get_or_create_chart(slice_name: str, datasource_id: int, viz_type: str, params: dict, query: dict) -> int:
    resp = session.get(
        f"{BASE}/api/v1/chart/",
        params={"q": f"(filters:!((col:slice_name,opr:eq,value:'{slice_name}')))"},
    )
    resp.raise_for_status()
    results = resp.json()["result"]

    print(f"Chart: {slice_name}")
    verify_chart_data(datasource_id, [query])

    body = {
        "slice_name": slice_name,
        "viz_type": viz_type,
        "datasource_id": datasource_id,
        "datasource_type": "table",
        "params": json.dumps(params),
    }
    if results:
        chart_id = results[0]["id"]
        r = session.put(f"{BASE}/api/v1/chart/{chart_id}", json={"params": json.dumps(params)})
        r.raise_for_status()
        return chart_id

    resp = session.post(f"{BASE}/api/v1/chart/", json=body)
    resp.raise_for_status()
    return resp.json()["id"]


def main():
    login()
    db_id = get_or_create_database()
    print(f"Database id: {db_id}")

    ds_daily = get_or_create_dataset(db_id, "fct_daily_taxi_revenue")
    ds_hourly = get_or_create_dataset(db_id, "fct_hourly_taxi_demand")
    ds_weather = get_or_create_dataset(db_id, "fct_weather_impact")
    ds_311 = get_or_create_dataset(db_id, "fct_311_borough_trends")
    print(f"Datasets: daily={ds_daily} hourly={ds_hourly} weather={ds_weather} c311={ds_311}")

    charts = {}

    charts["revenue"] = get_or_create_chart(
        "Daily Taxi Revenue - January 2024",
        ds_daily,
        "echarts_timeseries_line",
        {
            "datasource": f"{ds_daily}__table",
            "viz_type": "echarts_timeseries_line",
            "x_axis": "pickup_date",
            "time_grain_sqla": "P1D",
            "metrics": [metric("total_revenue", "SUM", "Total Revenue")],
            "groupby": [],
            "adhoc_filters": [],
            "row_limit": 10000,
            "x_axis_sort_asc": True,
        },
        {
            "columns": ["pickup_date"],
            "metrics": [metric("total_revenue", "SUM", "Total Revenue")],
            "groupby": ["pickup_date"],
            "row_limit": 100,
            "time_range": "No filter",
        },
    )

    charts["hourly_demand"] = get_or_create_chart(
        "Taxi Demand by Hour of Day",
        ds_hourly,
        "dist_bar",
        {
            "datasource": f"{ds_hourly}__table",
            "viz_type": "dist_bar",
            "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["pickup_hour"],
            "adhoc_filters": [],
            "row_limit": 24,
            "order_desc": False,
        },
        {
            "columns": ["pickup_hour"],
            "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["pickup_hour"],
            "row_limit": 24,
            "time_range": "No filter",
        },
    )

    charts["weather"] = get_or_create_chart(
        "Daily Trips vs Max Temperature",
        ds_weather,
        "echarts_timeseries_line",
        {
            "datasource": f"{ds_weather}__table",
            "viz_type": "echarts_timeseries_line",
            "x_axis": "pickup_date",
            "time_grain_sqla": "P1D",
            "metrics": [
                metric("trip_count", "SUM", "Trips"),
                metric("tmax_c", "AVG", "Max Temp (C)"),
            ],
            "groupby": [],
            "adhoc_filters": [],
            "row_limit": 10000,
            "x_axis_sort_asc": True,
        },
        {
            "columns": ["pickup_date"],
            "metrics": [metric("trip_count", "SUM", "Trips"), metric("tmax_c", "AVG", "Max Temp (C)")],
            "groupby": ["pickup_date"],
            "row_limit": 100,
            "time_range": "No filter",
        },
    )

    charts["complaints"] = get_or_create_chart(
        "Top 311 Complaint Types",
        ds_311,
        "dist_bar",
        {
            "datasource": f"{ds_311}__table",
            "viz_type": "dist_bar",
            "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": ["complaint_type"],
            "adhoc_filters": [],
            "row_limit": 10,
            "order_desc": True,
        },
        {
            "columns": ["complaint_type"],
            "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": ["complaint_type"],
            "orderby": [[metric("request_count", "SUM", "Requests"), False]],
            "row_limit": 10,
            "time_range": "No filter",
        },
    )

    charts["borough"] = get_or_create_chart(
        "311 Requests by Borough",
        ds_311,
        "pie",
        {
            "datasource": f"{ds_311}__table",
            "viz_type": "pie",
            "metric": metric("request_count", "SUM", "Requests"),
            "groupby": ["borough"],
            "adhoc_filters": [],
            "row_limit": 10,
        },
        {
            "columns": ["borough"],
            "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": ["borough"],
            "row_limit": 10,
            "time_range": "No filter",
        },
    )

    print("Chart ids:", charts)

    # Dashboard
    dash_results = []
    resp = session.get(f"{BASE}/api/v1/dashboard/")
    for d in resp.json().get("result", []):
        if d["dashboard_title"] == "NYC Urban Mobility":
            dash_results.append(d)

    grid = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
        "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": ["ROW-1", "ROW-2", "ROW-3"], "parents": ["ROOT_ID"]},
    }
    row_defs = [
        ("ROW-1", ["CHART-revenue"]),
        ("ROW-2", ["CHART-hourly_demand", "CHART-weather"]),
        ("ROW-3", ["CHART-complaints", "CHART-borough"]),
    ]
    for row_id, chart_keys in row_defs:
        grid[row_id] = {"type": "ROW", "id": row_id, "children": chart_keys, "parents": ["ROOT_ID", "GRID_ID"], "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        width = 12 // len(chart_keys)
        for key in chart_keys:
            name = key.replace("CHART-", "")
            grid[key] = {
                "type": "CHART",
                "id": key,
                "children": [],
                "parents": ["ROOT_ID", "GRID_ID", row_id],
                "meta": {"width": width, "height": 50, "chartId": charts[name], "sliceName": name},
            }

    body = {
        "dashboard_title": "NYC Urban Mobility",
        "position_json": json.dumps(grid),
        "css": "",
        "json_metadata": json.dumps({"show_native_filters": False}),
        "published": True,
    }

    if dash_results:
        dash_id = dash_results[0]["id"]
        r = session.put(f"{BASE}/api/v1/dashboard/{dash_id}", json=body)
        r.raise_for_status()
        print(f"Updated dashboard id={dash_id}")
    else:
        r = session.post(f"{BASE}/api/v1/dashboard/", json=body)
        r.raise_for_status()
        dash_id = r.json()["id"]
        print(f"Created dashboard id={dash_id}")

    # position_json alone doesn't associate charts with the dashboard in this
    # API version - each chart needs its `dashboards` field set explicitly.
    for chart_id in charts.values():
        r = session.put(f"{BASE}/api/v1/chart/{chart_id}", json={"dashboards": [dash_id]})
        r.raise_for_status()

    print(f"Dashboard URL: {BASE}/superset/dashboard/{dash_id}/")


if __name__ == "__main__":
    main()
