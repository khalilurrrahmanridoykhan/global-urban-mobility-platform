select
    location_id::int as location_id,
    zone,
    borough,
    the_geom_json
from {{ source('raw', 'raw_taxi_zones') }}
