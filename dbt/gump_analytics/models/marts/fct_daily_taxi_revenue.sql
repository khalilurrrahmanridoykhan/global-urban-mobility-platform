select
    pickup_date,
    to_char(pickup_date, 'Day')  as day_name,
    extract(isodow from pickup_date)::int as day_of_week,
    extract(isodow from pickup_date) in (6, 7) as is_weekend,
    count(*)                   as trip_count,
    sum(total_amount)          as total_revenue,
    sum(fare_amount)           as total_fare,
    sum(tip_amount)            as total_tip,
    sum(tolls_amount)          as total_tolls,
    avg(total_amount)          as avg_total_amount,
    avg(trip_distance_miles)   as avg_trip_distance_miles,
    avg(trip_duration_minutes) as avg_trip_duration_minutes
from {{ ref('stg_nyc_taxi') }}
group by 1
