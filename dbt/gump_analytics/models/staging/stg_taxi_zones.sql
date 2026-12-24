select
    location_id::int as location_id,
    zone,
    borough
from {{ source('raw', 'raw_taxi_zones') }}
