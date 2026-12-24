select
    location_id,
    zone,
    borough
from {{ ref('stg_taxi_zones') }}
