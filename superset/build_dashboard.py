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

# Official Mapbox style URIs (same ones Superset's own example dashboards
# use). mapbox-gl.js needs a real MAPBOX_API_KEY to render any basemap at
# all, and only fully trusts its own `mapbox://styles/...` identifiers -
# plain https:// style.json URLs (e.g. CARTO's) loaded as JSON fine but the
# tile layers silently failed to paint. Requires MAPBOX_API_KEY in .env.
CARTO_VOYAGER = "mapbox://styles/mapbox/light-v9"
CARTO_DARK = "mapbox://styles/mapbox/dark-v9"

JAN_2024 = "2024-01-01 : 2024-02-01"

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
        dataset_id = results[0]["id"]
        session.put(f"{BASE}/api/v1/dataset/{dataset_id}/refresh")
        return dataset_id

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
        # Update viz_type/datasource too, not just params - otherwise a
        # chart whose viz_type changed between script revisions keeps
        # rendering with its old engine reading params meant for the new one.
        r = session.put(
            f"{BASE}/api/v1/chart/{chart_id}",
            json={
                "params": json.dumps(params),
                "viz_type": viz_type,
                "datasource_id": datasource_id,
                "datasource_type": "table",
            },
        )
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
    """Four-tab layout: Overview, Geography, Taxi Patterns, City Services."""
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

    # Each row entry: (list_of_chart_keys, row_height)
    tabs = {
        "TAB-overview": ("Overview", [
            (["kpi_trips", "kpi_revenue", "kpi_311", "kpi_resolution"], 32),
            (["revenue", "trip_count_trend"], 55),
            (["fare_vs_tip", "weekday_pattern"], 55),
            (["calendar"], 60),
        ]),
        "TAB-geo": ("Geography", [
            (["zone_map"], 75),
            (["hex_map"], 75),
            (["top_zones_trips", "top_zones_revenue"], 55),
        ]),
        "TAB-taxi": ("Taxi Patterns", [
            (["hourly_demand", "avg_distance_by_hour"], 55),
            (["weather", "avg_fare_by_hour"], 55),
        ]),
        "TAB-311": ("City Services (311)", [
            (["complaints", "borough"], 55),
            (["c311_daily_trend", "agency"], 55),
            (["resolution_by_type"], 55),
        ]),
    }

    for tab_id, (label, rows) in tabs.items():
        row_ids = []
        for i, (row_keys, row_height) in enumerate(rows):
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
                        "height": row_height,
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

    # ---------- Overview: KPI total cards ----------
    # big_number_total aggregates the whole time_range into one value - unlike
    # big_number (with time_grain_sqla set), which groups by day/week/etc and
    # displays only the LAST bucket's value as the headline. That mismatch
    # made "Total Trips - January 2024" silently show just Jan 31's count
    # instead of the month's total, so these use big_number_total (no
    # trend-line sparkline, but a correct number) instead.
    def kpi_total(slice_name, ds_id, granularity, col, agg, label, subheader, fmt="SMART_NUMBER"):
        return get_or_create_chart(
            slice_name, ds_id, "big_number_total",
            {
                "datasource": f"{ds_id}__table", "viz_type": "big_number_total",
                "metric": metric(col, agg, label),
                "granularity_sqla": granularity,
                "time_range": JAN_2024, "adhoc_filters": [],
                "subheader": subheader, "y_axis_format": fmt,
                "header_font_size": 0.4, "subheader_font_size": 0.15,
            },
            {
                "metrics": [metric(col, agg, label)], "row_limit": 1,
                "time_range": JAN_2024, "granularity": granularity,
                "is_timeseries": False,
            },
        )

    charts["kpi_trips"] = kpi_total(
        "KPI - Total Taxi Trips", ds_daily, "pickup_date", "trip_count", "SUM", "Total Trips", "January 2024")
    charts["kpi_revenue"] = kpi_total(
        "KPI - Total Taxi Revenue", ds_daily, "pickup_date", "total_revenue", "SUM", "Total Revenue", "January 2024 (USD)", "$,.3s")
    charts["kpi_311"] = kpi_total(
        "KPI - Total 311 Requests", ds_311, "created_date_only", "request_count", "SUM", "Total Requests", "January 2024, all boroughs")
    charts["kpi_resolution"] = kpi_total(
        "KPI - Avg 311 Resolution Hours", ds_311, "created_date_only", "avg_resolution_hours", "AVG", "Avg Resolution (hrs)", "Across all complaint types")

    # ---------- Overview: trend charts ----------
    def area_line(slice_name, ds_id, x_col, metrics, color_scheme="echarts4"):
        return get_or_create_chart(
            slice_name, ds_id, "echarts_timeseries_line",
            {
                "datasource": f"{ds_id}__table", "viz_type": "echarts_timeseries_line",
                "x_axis": x_col, "time_grain_sqla": "P1D",
                "metrics": metrics, "groupby": [], "adhoc_filters": [],
                "row_limit": 10000, "x_axis_sort_asc": True,
                "contributionMode": None, "area": True, "opacity": 0.3,
                "markerEnabled": True, "markerSize": 6,
                "color_scheme": color_scheme, "seriesType": "line",
                "x_axis_title": "Date", "x_axis_title_margin": 30,
                "y_axis_title_margin": 50, "show_legend": True,
            },
            {
                "columns": [x_col], "metrics": metrics, "groupby": [x_col],
                "row_limit": 100, "time_range": "No filter",
            },
        )

    charts["revenue"] = area_line(
        "Daily Taxi Revenue - January 2024", ds_daily, "pickup_date",
        [metric("total_revenue", "SUM", "Total Revenue")])

    charts["trip_count_trend"] = area_line(
        "Daily Trip Count Trend", ds_daily, "pickup_date",
        [metric("trip_count", "SUM", "Trip Count")], color_scheme="supersetColors")

    charts["fare_vs_tip"] = area_line(
        "Daily Fare vs Tip Revenue", ds_daily, "pickup_date",
        [metric("total_fare", "SUM", "Fare"), metric("total_tip", "SUM", "Tip")],
        color_scheme="googleCategory10c")

    # Weekday pattern: numeric day_of_week on the x-axis, sorted ascending
    # (Mon=1 ... Sun=7) so bars read left-to-right in calendar order.
    charts["weekday_pattern"] = get_or_create_chart(
        "Average Trips by Day of Week", ds_daily, "echarts_timeseries_bar",
        {
            "datasource": f"{ds_daily}__table", "viz_type": "echarts_timeseries_bar",
            "x_axis": "day_of_week", "metrics": [metric("trip_count", "AVG", "Avg Trips")],
            "groupby": [], "adhoc_filters": [], "row_limit": 7, "x_axis_sort_asc": True,
            "color_scheme": "bnbColors", "x_axis_title": "Day of Week (1=Mon, 7=Sun)",
            "show_legend": False,
        },
        {
            "columns": ["day_of_week"], "metrics": [metric("trip_count", "AVG", "Avg Trips")],
            "groupby": ["day_of_week"], "row_limit": 7, "time_range": "No filter",
        },
    )

    charts["calendar"] = get_or_create_chart(
        "Daily Trip Volume Calendar", ds_daily, "cal_heatmap",
        {
            "datasource": f"{ds_daily}__table", "viz_type": "cal_heatmap",
            "granularity_sqla": "pickup_date", "time_grain_sqla": "P1D",
            "metrics": [metric("trip_count", "SUM", "Trips")],
            "domain_granularity": "month", "subdomain_granularity": "day",
            "adhoc_filters": [], "linear_color_scheme": "schemeOrRd", "cell_size": 28,
            "cell_padding": 3, "steps": 8, "time_range": JAN_2024,
        },
        {
            "columns": ["pickup_date"], "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["pickup_date"], "row_limit": 31, "time_range": "No filter",
        },
    )

    # ---------- Geography ----------
    charts["zone_map"] = get_or_create_chart(
        "Taxi Demand by Zone (Map)", ds_zones, "deck_polygon",
        {
            "datasource": f"{ds_zones}__table", "viz_type": "deck_polygon",
            "line_column": "the_geom_json", "line_type": "json", "reverse_long_lat": False,
            "metric": metric("trip_count", "SUM", "Trips"),
            "point_radius_fixed": {"type": "fix", "value": 500},
            "filled": True, "stroked": True, "extruded": False, "multiplier": 1,
            "js_columns": ["zone", "borough"], "js_data_mutator": "", "js_tooltip": "", "js_onclick_href": "",
            "mapbox_style": CARTO_VOYAGER,
            "viewport": {"longitude": -73.97, "latitude": 40.73, "zoom": 10.2, "bearing": 0, "pitch": 0},
            "adhoc_filters": [], "groupby": ["location_id", "zone", "borough"], "row_limit": 1000,
            "color_scheme": "supersetColors", "linear_color_scheme": "schemeYlOrRd",
            "opacity": 70,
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
            "mapbox_style": CARTO_DARK,
            "viewport": {"longitude": -73.97, "latitude": 40.73, "zoom": 10.2, "bearing": 0, "pitch": 35},
            "adhoc_filters": [], "row_limit": 50000, "linear_color_scheme": "schemeYlOrRd",
        },
        {"columns": ["longitude", "latitude"], "metrics": ["count"], "row_limit": 5, "time_range": "No filter"},
    )

    def top_zones(slice_name, col, label, color):
        return get_or_create_chart(
            slice_name, ds_zones, "echarts_timeseries_bar",
            {
                "datasource": f"{ds_zones}__table", "viz_type": "echarts_timeseries_bar",
                "x_axis": "zone", "metrics": [metric(col, "SUM", label)],
                "groupby": [], "adhoc_filters": [], "row_limit": 15,
                "order_desc": True, "color_scheme": color, "show_legend": False,
                "orientation": "horizontal",
            },
            {
                "columns": ["zone"], "metrics": [metric(col, "SUM", label)],
                "groupby": ["zone"], "orderby": [[metric(col, "SUM", label), False]],
                "row_limit": 15, "time_range": "No filter",
            },
        )

    charts["top_zones_trips"] = top_zones("Top 15 Zones by Trip Count", "trip_count", "Trips", "lyftColors")
    charts["top_zones_revenue"] = top_zones("Top 15 Zones by Revenue", "total_revenue", "Revenue", "googleCategory20c")

    # ---------- Taxi Patterns ----------
    charts["hourly_demand"] = get_or_create_chart(
        "Taxi Demand by Hour of Day", ds_hourly, "echarts_timeseries_bar",
        {
            "datasource": f"{ds_hourly}__table", "viz_type": "echarts_timeseries_bar",
            "x_axis": "pickup_hour", "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": [], "adhoc_filters": [], "row_limit": 24, "x_axis_sort_asc": True,
            "color_scheme": "d3Category20", "show_legend": False, "x_axis_title": "Hour of Day",
        },
        {
            "columns": ["pickup_hour"], "metrics": [metric("trip_count", "SUM", "Trips")],
            "groupby": ["pickup_hour"], "row_limit": 24, "time_range": "No filter",
        },
    )

    charts["avg_distance_by_hour"] = get_or_create_chart(
        "Average Trip Distance by Hour", ds_hourly, "echarts_timeseries_line",
        {
            "datasource": f"{ds_hourly}__table", "viz_type": "echarts_timeseries_line",
            "x_axis": "pickup_hour", "metrics": [metric("avg_trip_distance_miles", "AVG", "Avg Distance (mi)")],
            "groupby": [], "adhoc_filters": [], "row_limit": 24, "x_axis_sort_asc": True,
            "area": True, "opacity": 0.3, "markerEnabled": True, "color_scheme": "echarts4",
            "x_axis_title": "Hour of Day", "show_legend": False,
        },
        {
            "columns": ["pickup_hour"], "metrics": [metric("avg_trip_distance_miles", "AVG", "Avg Distance")],
            "groupby": ["pickup_hour"], "row_limit": 24, "time_range": "No filter",
        },
    )

    charts["weather"] = area_line(
        "Daily Trips vs Max Temperature", ds_weather, "pickup_date",
        [metric("trip_count", "SUM", "Trips"), metric("tmax_c", "AVG", "Max Temp (C)")],
        color_scheme="d3Category10")

    charts["avg_fare_by_hour"] = get_or_create_chart(
        "Average Fare by Hour", ds_hourly, "echarts_timeseries_bar",
        {
            "datasource": f"{ds_hourly}__table", "viz_type": "echarts_timeseries_bar",
            "x_axis": "pickup_hour", "metrics": [metric("avg_fare_amount", "AVG", "Avg Fare ($)")],
            "groupby": [], "adhoc_filters": [], "row_limit": 24, "x_axis_sort_asc": True,
            "color_scheme": "preset1", "show_legend": False, "x_axis_title": "Hour of Day",
        },
        {
            "columns": ["pickup_hour"], "metrics": [metric("avg_fare_amount", "AVG", "Avg Fare")],
            "groupby": ["pickup_hour"], "row_limit": 24, "time_range": "No filter",
        },
    )

    # ---------- City Services (311) ----------
    charts["complaints"] = get_or_create_chart(
        "Top 311 Complaint Types", ds_311, "echarts_timeseries_bar",
        {
            "datasource": f"{ds_311}__table", "viz_type": "echarts_timeseries_bar",
            "x_axis": "complaint_type", "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": [], "adhoc_filters": [], "row_limit": 10, "order_desc": True,
            "color_scheme": "googleCategory20c", "show_legend": False, "orientation": "horizontal",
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
            "color_scheme": "lyftColors", "show_labels_threshold": 5,
            "label_type": "key_percent", "show_legend": True, "donut": True,
        },
        {
            "columns": ["borough"], "metrics": [metric("request_count", "SUM", "Requests")],
            "groupby": ["borough"], "row_limit": 10, "time_range": "No filter",
        },
    )

    charts["c311_daily_trend"] = area_line(
        "Daily 311 Volume Trend", ds_311, "created_date_only",
        [metric("request_count", "SUM", "Requests")], color_scheme="bnbColors")

    charts["agency"] = get_or_create_chart(
        "311 Requests by Agency", ds_311_pts, "echarts_timeseries_bar",
        {
            "datasource": f"{ds_311_pts}__table", "viz_type": "echarts_timeseries_bar",
            "x_axis": "agency", "metrics": ["count"],
            "groupby": [], "adhoc_filters": [], "row_limit": 10, "order_desc": True,
            "color_scheme": "d3Category20b", "show_legend": False, "orientation": "horizontal",
        },
        {
            "columns": ["agency"], "metrics": ["count"], "groupby": ["agency"],
            "orderby": [["count", False]], "row_limit": 10, "time_range": "No filter",
        },
    )

    charts["resolution_by_type"] = get_or_create_chart(
        "Avg Resolution Time by Complaint Type", ds_311, "echarts_timeseries_bar",
        {
            "datasource": f"{ds_311}__table", "viz_type": "echarts_timeseries_bar",
            "x_axis": "complaint_type", "metrics": [metric("avg_resolution_hours", "AVG", "Avg Hours")],
            "groupby": [], "adhoc_filters": [], "row_limit": 10, "order_desc": True,
            "color_scheme": "googleCategory10c", "show_legend": False, "orientation": "horizontal",
        },
        {
            "columns": ["complaint_type"], "metrics": [metric("avg_resolution_hours", "AVG", "Avg Hours")],
            "groupby": ["complaint_type"], "orderby": [[metric("avg_resolution_hours", "AVG", "Avg Hours"), False]],
            "row_limit": 10, "time_range": "No filter",
        },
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
                "color_scheme": "echarts4",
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
