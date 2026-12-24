select
    unique_key,
    created_date,
    closed_date,
    created_date_only::date as created_date_only,
    resolution_hours::float as resolution_hours,
    agency,
    complaint_type,
    descriptor,
    borough,
    latitude::float  as latitude,
    longitude::float as longitude
from {{ source('raw', 'raw_nyc_311') }}
