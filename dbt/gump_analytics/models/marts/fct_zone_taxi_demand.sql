-- One row per pickup-zone polygon *part*, for the dashboard's zone-level
-- choropleth map. Superset's deck.gl Polygon chart ("json" line_type) reads
-- `the_geom_json` as a bare [[lng, lat], ...] ring per row, not a full
-- GeoJSON geometry - it has no native MultiPolygon support. NYC zones like
-- JFK Airport or Jamaica Bay are true MultiPolygons (disjoint land pieces),
-- so each part is exploded into its own row here (sharing the zone's
-- metrics) rather than only drawing the first part and silently dropping
-- the rest of the shape.
with trips as (
    select
        pickup_location_id,
        count(*)                   as trip_count,
        sum(total_amount)          as total_revenue,
        avg(trip_distance_miles)   as avg_trip_distance_miles,
        avg(trip_duration_minutes) as avg_trip_duration_minutes
    from {{ ref('stg_nyc_taxi') }}
    group by 1
),

zone_polygons as (
    select
        zones.location_id,
        zones.zone,
        zones.borough,
        (polygon_part -> 0)::text as the_geom_json
    from {{ ref('dim_taxi_zones') }} as zones
    cross join lateral jsonb_array_elements(zones.the_geom_json::jsonb -> 'coordinates') as polygon_part
    where zones.the_geom_json is not null
)

select
    zone_polygons.location_id,
    zone_polygons.zone,
    zone_polygons.borough,
    zone_polygons.the_geom_json,
    coalesce(trips.trip_count, 0)                as trip_count,
    coalesce(trips.total_revenue, 0)              as total_revenue,
    trips.avg_trip_distance_miles,
    trips.avg_trip_duration_minutes
from zone_polygons
left join trips
    on zone_polygons.location_id = trips.pickup_location_id
