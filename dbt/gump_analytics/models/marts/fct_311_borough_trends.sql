select
    created_date_only,
    borough,
    complaint_type,
    count(*)               as request_count,
    avg(resolution_hours)  as avg_resolution_hours
from {{ ref('stg_nyc_311') }}
group by 1, 2, 3
