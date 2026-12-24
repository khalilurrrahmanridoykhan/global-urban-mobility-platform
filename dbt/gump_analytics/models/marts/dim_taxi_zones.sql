select
    location_id,
    zone,
    borough,
    the_geom_json
from {{ ref('stg_taxi_zones') }}
