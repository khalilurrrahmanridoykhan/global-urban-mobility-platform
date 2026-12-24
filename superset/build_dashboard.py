"""One-off script: registers the Gold-layer Postgres connection + datasets,
builds every chart, and assembles them into a tabbed, filterable dashboard
via the Superset REST API. Not part of the running stack - run manually
after `docker compose up -d superset` to (re)provision the demo dashboard:

    source .venv/bin/activate && python3 superset/build_dashboard.py

Idempotent: re-running finds existing objects by name and updates them in
place instead of duplicating them.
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
    session.headers.update({"X-CSRFToken": csrf.json()["result"], "Referer": BASE + "/"})


def get_or_create_database():
    resp = session.get(
        f"{BASE}/api/v1/database/",
        params={"q": "(filters:!((col:database_name,opr:eq,value:gump_gold)))"},
    )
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


def verify_chart_data(datasource_id: int, query: dict):
    resp = session.post(
        f"{BASE}/api/v1/chart/data",
        json={
            "datasource": {"id": datasource_id, "type": "table"},
            "force": False,
            "queries": [query],
            "result_format": "json",
            "result_type": "full",
        },
    )
    resp.raise_for_status()
    result = resp.json()["result"][0]
    if result.get("status") != "success":
        raise RuntimeError(f"Chart data query failed: {result.get('error')}")
    print(f"    verified: {result['rowcount']} rows")


def get_or_create_chart(slice_name: str, datasource_id: int, viz_type: str, params: dict, query: dict | None) -> int:
    print(f"Chart: {slice_name}")
    if query is not None:
        verify_chart_data(datasource_id, query)

    resp = session.get(
        f"{BASE}/api/v1/chart/",
        params={"q": f"(filters:!((col:slice_name,opr:eq,value:'{slice_name}')))"},
    )
    resp.raise_for_status()
    results = resp.json()["result"]

    if results:
        chart_id = results[0]["id"]
        r = session.put(f"{BASE}/api/v1/chart/{chart_id}", json={"params": json.dumps(params)})
        r.raise_for_status()
        return chart_id

    body = {
        "slice_name": slice_name,
        "viz_type": viz_type,
        "datasource_id": datasource_id,
        "datasource_type": "table",
        "params": json.dumps(params),
    }
    resp = session.post(f"{BASE}/api/v1/chart/", json=body)
    resp.raise_for_status()
    return resp.json()["id"]


def build_layout(charts: dict) -> dict:
    """Four-tab layout: Overview (KPIs), Geography (maps), Taxi Patterns,
    City Services (311). Returns a Superset v2 position_json dict."""
    grid = {
        "DASHBOARD_VERSION_KEY": "v2",
        "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
        "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": ["TABS-main"], "parents": ["ROOT_ID"]},
        "TABS-main": {
            "type": "TABS",
            "id": "TABS-main",
            "children": ["TAB-overview", "TAB-geo", "TAB-taxi", "TAB-311"],
            "parents": ["ROOT_ID", "GRID_ID"],
        },
        "HEADER_ID": {"type": "HEADER", "id": "HEADER_ID", "meta": {"text": "NYC Urban Mobility & Intelligence Platform"}},
    }

    tabs = {
        "TAB-overview": ("Overview", [
            ["kpi_trips", "kpi_revenue", "kpi_311", "kpi_resolution"],
            ["revenue"],
            ["calendar"],
        ]),
        "TAB-geo": ("Geography", [
            ["zone_map"],
            ["hex_map"],
        ]),
        "TAB-taxi": ("Taxi Patterns", [
            ["hourly_demand", "weather"],
        ]),
        "TAB-311": ("City Services (311)", [
            ["complaints", "borough"],
        ]),
    }

    for tab_id, (label, rows) in tabs.items():
        row_ids = []
        for i, row_keys in enumerate(rows):
            row_id = f"ROW-{tab_id}-{i}"
            row_ids.append(row_id)
            width = max(12 // len(row_keys), 3)
            children = []
            for key in row_keys:
                chart_key = f"CHART-{key}"
                children.append(chart_key)
                grid[chart_key] = {
                    "type": "CHART",
                    "id": chart_key,
                    "children": [],
                    "parents": ["ROOT_ID", "GRID_ID", "TABS-main", tab_id, row_id],
                    "meta": {
                        "width": width,
                        "height": 25 if key.startswith("kpi_") else 50,
                        "chartId": charts[key],
                        "sliceName": key,
                    },
                }
            grid[row_id] = {
                "type": "ROW",
                "id": row_id,
                "children": children,
                "parents": ["ROOT_ID", "GRID_ID", "TABS-main", tab_id],
                "meta": {"background": "BACKGROUND_TRANSPARENT"},
            }
        grid[tab_id] = {
            "type": "TAB",
            "id": tab_id,
            "children": row_ids,
            "parents": ["ROOT_ID", "GRID_ID", "TABS-main"],
            "meta": {"text": label},
        }

    return grid


def main():
    login()
    db_id = get_or_create_database()
    print(f"Database id: {db_id}")

    ds_daily = get_or_create_dataset(db_id, "fct_daily_taxi_revenue")
    ds_hourly = get_or_create_dataset(db_id, "fct_hourly_taxi_demand")
    ds_weather = get_or_create_dataset(db_id, "fct_weather_impact")
    ds_311 = get_or_create_dataset(db_id, "fct_311_borough_trends")
    ds_zones = get_or_create_dataset(db_id, "fct_zone_taxi_demand")
    ds_311_pts = get_or_create_dataset(db_id, "fct_311_locations")
    print(
        f"Datasets: daily={ds_daily} hourly={ds_hourly} weather={ds_weather} "
        f"c311={ds_311} zones={ds_zones} pts={ds_311_pts}"
    )

    charts = {}

    charts["kpi_trips"] = get_or_create_chart(
        "KPI - Total Taxi Trips", ds_daily, "big_number_total",
        {
            "datasource": f"{ds_daily}__table", "viz_type": "big_number_total",
            "metric": metric("trip_count", "SUM", "Total Trips"),
            "adhoc_filters": [], "subheader": "January 2024",
            "y_axis_format": "SMART_NUMBER", "header_font_size": 0.4, "subheader_font_size": 0.15,
        },
        {"metrics": [metric("trip_count", "SUM", "Total Trips")], "row_limit": 1, "time_range": "No filter"},
    )

    charts["kpi_revenue"] = get_or_create_chart(
        "KPI - Total Taxi Revenue", ds_daily, "big_number_total",
        {
            "datasource": f"{ds_daily}__table", "viz_type": "big_number_total",
            "metric": metric("total_revenue", "SUM", "Total Revenue"),
            "adhoc_filters": [], "subheader": "January 2024 (USD)",
            "y_axis_format": "$,.3s", "header_font_size": 0.4, "subheader_font_size": 0.15,
        },
        {"metrics": [metric("total_revenue", "SUM", "Total Revenue")], "row_limit": 1, "time_range": "No filter"},
    )

    charts["kpi_311"] = get_or_create_chart(
        "KPI - Total 311 Requests", ds_311, "big_number_total",
        {
            "datasource": f"{ds_311}__table", "viz_type": "big_number_total",
            "metric": metric("request_count", "SUM", "Total Requests"),
            "adhoc_filters": [], "subheader": "January 2024, all boroughs",
            "y_axis_format": "SMART_NUMBER", "header_font_size": 0.4, "subheader_font_size": 0.15,
        },
        {"metrics": [metric("request_count", "SUM", "Total Requests")], "row_limit": 1, "time_range": "No filter"},
    )

    charts["kpi_resolution"] = get_or_create_chart(
        "KPI - Avg 311 Resolution Hours", ds_311, "big_number_total",
        {
            "datasource": f"{ds_311}__table", "viz_type": "big_number_total",
            "metric": metric("avg_resolution_hours", "AVG", "Avg Resolution (hrs)"),
            "adhoc_filters": [], "subheader": "Across all complaint types",
            "y_axis_format": "SMART_NUMBER", "header_font_size": 0.4, "subheader_font_size": 0.15,
        },
        {"metrics": [metric("avg_resolution_hours", "AVG", "Avg Resolution (hrs)")], "row_limit": 1, "time_range": "No filter"},
    )

    charts["revenue"] = get_or_create_chart(
        "Daily Taxi Revenue - January 2024", ds_daily, "echarts_timeseries_line",
        {
            "datasource": f"{ds_daily}__table", "viz_type": "echarts_timeseries_line",
            "x_axis": "pickup_date", "time_grain_sqla": "P1D",
            "metrics": [metric("total_revenue", "SUM", "Total Revenue")],
            "groupby": [], "adhoc_filters": [], "row_limit": 10000, "x_axis_sort_asc": True,
        },
        {
            "columns": ["pickup_date"], "metrics": [metric("total_revenue", "SUM", "Total Revenue")],
            "groupby": ["pickup_date"], "row_limit": 100, "time_range": "No filter",
        },
    )

    charts["calendar"] = get_or_create_chart(
        "Daily Trip Volume Calendar", ds_daily, "cal_heatmap",
        {
            "datasource": f"{ds_daily}__table", "viz_type": "cal_heatmap",
            "granularity_sqla": "pickup_date", "time_grain_sqla": "P1D",
            "metrics": [metric("trip_count", "SUM", "Trips")],
            "domain_granularity": "month", "subdomain_granularity": "day",
            "adhoc_filters": [], "linear_color_scheme": "schemeBlues", "cell_size": 10,
            # cal_heatmap computes its grid layout from since/until, so it
            # can't fall back on "No filter" like the other charts here.
            "time_range": "2024-01-01 : 2024-02-01",
        },
        {
            "columns": ["pickup_date"], "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["pickup_date"], "row_limit": 31, "time_range": "No filter",
        },
    )

    charts["hourly_demand"] = get_or_create_chart(
        "Taxi Demand by Hour of Day", ds_hourly, "dist_bar",
        {
            "datasource": f"{ds_hourly}__table", "viz_type": "dist_bar",
            "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["pickup_hour"], "adhoc_filters": [], "row_limit": 24, "order_desc": False,
        },
        {
            "columns": ["pickup_hour"], "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["pickup_hour"], "row_limit": 24, "time_range": "No filter",
        },
    )

    charts["weather"] = get_or_create_chart(
        "Daily Trips vs Max Temperature", ds_weather, "echarts_timeseries_line",
        {
            "datasource": f"{ds_weather}__table", "viz_type": "echarts_timeseries_line",
            "x_axis": "pickup_date", "time_grain_sqla": "P1D",
            "metrics": [metric("trip_count", "SUM", "Trips"), metric("tmax_c", "AVG", "Max Temp (C)")],
            "groupby": [], "adhoc_filters": [], "row_limit": 10000, "x_axis_sort_asc": True,
        },
        {
            "columns": ["pickup_date"],
            "metrics": [metric("trip_count", "SUM", "Trips"), metric("tmax_c", "AVG", "Max Temp (C)")],
            "groupby": ["pickup_date"], "row_limit": 100, "time_range": "No filter",
        },
    )

    charts["complaints"] = get_or_create_chart(
        "Top 311 Complaint Types", ds_311, "dist_bar",
        {
            "datasource": f"{ds_311}__table", "viz_type": "dist_bar",
            "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": ["complaint_type"], "adhoc_filters": [], "row_limit": 10, "order_desc": True,
        },
        {
            "columns": ["complaint_type"], "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": ["complaint_type"], "orderby": [[metric("request_count", "SUM", "Requests"), False]],
            "row_limit": 10, "time_range": "No filter",
        },
    )

    charts["borough"] = get_or_create_chart(
        "311 Requests by Borough", ds_311, "pie",
        {
            "datasource": f"{ds_311}__table", "viz_type": "pie",
            "metric": metric("request_count", "SUM", "Requests"),
            "groupby": ["borough"], "adhoc_filters": [], "row_limit": 10,
        },
        {
            "columns": ["borough"], "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": ["borough"], "row_limit": 10, "time_range": "No filter",
        },
    )

    charts["zone_map"] = get_or_create_chart(
        "Taxi Demand by Zone (Map)", ds_zones, "deck_polygon",
        {
            "datasource": f"{ds_zones}__table", "viz_type": "deck_polygon",
            "line_column": "the_geom_json", "line_type": "json", "reverse_long_lat": False,
            "metric": metric("trip_count", "SUM", "Trips"),
            "point_radius_fixed": {"type": "fix", "value": 500},
            "filled": True, "stroked": True, "extruded": False, "multiplier": 1,
            "js_columns": ["zone", "borough"], "js_data_mutator": "", "js_tooltip": "", "js_onclick_href": "",
            "mapbox_style": "mapbox://styles/mapbox/light-v9",
            "viewport": {"longitude": -73.97, "latitude": 40.73, "zoom": 10, "bearing": 0, "pitch": 0},
            "adhoc_filters": [], "groupby": ["location_id", "zone", "borough"], "row_limit": 1000,
            "color_scheme": "supersetColors", "linear_color_scheme": "schemeYlOrRd",
        },
        {
            "columns": ["location_id", "zone", "borough", "the_geom_json"],
            "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["location_id", "zone", "borough", "the_geom_json"],
            "row_limit": 5, "time_range": "No filter",
        },
    )

    charts["hex_map"] = get_or_create_chart(
        "311 Request Density (Hex Map)", ds_311_pts, "deck_hex",
        {
            "datasource": f"{ds_311_pts}__table", "viz_type": "deck_hex",
            "spatial": {"type": "latlong", "lonCol": "longitude", "latCol": "latitude"},
            "size": metric("unique_key", "COUNT", "Requests"),
            "point_radius_fixed": {"type": "fix", "value": 500},
            "grid_size": 40, "extruded": True,
            "js_columns": ["complaint_type", "borough"], "js_data_mutator": "", "js_tooltip": "", "js_onclick_href": "",
            "mapbox_style": "mapbox://styles/mapbox/dark-v9",
            "viewport": {"longitude": -73.97, "latitude": 40.73, "zoom": 10, "bearing": 0, "pitch": 30},
            "adhoc_filters": [], "row_limit": 50000, "linear_color_scheme": "schemeYlOrRd",
        },
        {"columns": ["longitude", "latitude"], "metrics": ["count"], "row_limit": 5, "time_range": "No filter"},
    )

    print("Chart ids:", charts)

    grid = build_layout(charts)

    native_filters = [
        {
            "id": "NATIVE_FILTER-borough",
            "name": "Borough",
            "filterType": "filter_select",
            "targets": [{"datasetId": ds_311, "column": {"name": "borough"}}],
            "defaultDataMask": {},
            "controlValues": {"enableEmptyFilter": False, "multiSelect": True},
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
        },
        {
            "id": "NATIVE_FILTER-date",
            "name": "Date Range",
            "filterType": "filter_time",
            "targets": [{"datasetId": ds_daily, "column": {"name": "pickup_date"}}],
            "defaultDataMask": {},
            "controlValues": {},
            "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
        },
    ]

    body = {
        "dashboard_title": "NYC Urban Mobility",
        "position_json": json.dumps(grid),
        "css": "",
        "json_metadata": json.dumps(
            {
                "show_native_filters": True,
                "native_filter_configuration": native_filters,
                "color_scheme": "supersetColors",
                "label_colors": {},
            }
        ),
        "published": True,
    }

    resp = session.get(f"{BASE}/api/v1/dashboard/")
    resp.raise_for_status()
    dash_results = [d for d in resp.json().get("result", []) if d["dashboard_title"] == "NYC Urban Mobility"]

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

    # position_json alone doesn't associate charts with the dashboard - each
    # chart needs its `dashboards` field set explicitly.
    for chart_id in charts.values():
        r = session.put(f"{BASE}/api/v1/chart/{chart_id}", json={"dashboards": [dash_id]})
        r.raise_for_status()

    print(f"Dashboard URL: {BASE}/superset/dashboard/{dash_id}/")


if __name__ == "__main__":
    main()
