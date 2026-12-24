select
    pickup_date,
    pickup_hour,
    pickup_borough,
    pickup_zone,
    count(*)                      as trip_count,
    avg(trip_distance_miles)      as avg_trip_distance_miles,
    avg(trip_duration_minutes)    as avg_trip_duration_minutes,
    avg(fare_amount)              as avg_fare_amount,
    sum(total_amount)             as total_revenue
from {{ ref('stg_nyc_taxi') }}
group by 1, 2, 3, 4
