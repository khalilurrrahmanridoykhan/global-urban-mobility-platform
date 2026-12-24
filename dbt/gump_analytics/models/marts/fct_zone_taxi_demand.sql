-- One row per pickup zone with a real polygon, for the dashboard's zone-level
-- choropleth map (Superset's deck.gl Polygon chart reads `the_geom_json`
-- directly as each row's GeoJSON geometry).
with trips as (
    select
        pickup_location_id,
        count(*)                   as trip_count,
        sum(total_amount)          as total_revenue,
        avg(trip_distance_miles)   as avg_trip_distance_miles,
        avg(trip_duration_minutes) as avg_trip_duration_minutes
    from {{ ref('stg_nyc_taxi') }}
    group by 1
)

select
    zones.location_id,
    zones.zone,
    zones.borough,
    zones.the_geom_json,
    coalesce(trips.trip_count, 0)                as trip_count,
    coalesce(trips.total_revenue, 0)              as total_revenue,
    trips.avg_trip_distance_miles,
    trips.avg_trip_duration_minutes
from {{ ref('dim_taxi_zones') }} as zones
left join trips
    on zones.location_id = trips.pickup_location_id
where zones.the_geom_json is not null
