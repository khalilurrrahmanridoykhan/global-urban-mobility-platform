select
    station_id,
    date::date as weather_date,
    tmax_c::float   as tmax_c,
    tmin_c::float   as tmin_c,
    precip_mm::float as precip_mm,
    snow_mm::float  as snow_mm
from {{ source('raw', 'raw_noaa_weather') }}
