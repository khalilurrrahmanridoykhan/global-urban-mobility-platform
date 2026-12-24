with daily_taxi as (
    select * from {{ ref('fct_daily_taxi_revenue') }}
),

weather as (
    select * from {{ ref('stg_noaa_weather') }}
)

select
    daily_taxi.pickup_date,
    daily_taxi.trip_count,
    daily_taxi.total_revenue,
    daily_taxi.avg_trip_duration_minutes,
    weather.tmax_c,
    weather.tmin_c,
    weather.precip_mm,
    weather.snow_mm
from daily_taxi
left join weather
    on daily_taxi.pickup_date = weather.weather_date
