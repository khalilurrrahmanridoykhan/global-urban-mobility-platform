-- Point-level 311 requests for the dashboard's hexbin density map. Kept as
-- its own Gold mart (rather than querying staging directly from the BI
-- tool) so the medallion boundary stays intact.
select
    unique_key,
    created_date_only,
    borough,
    complaint_type,
    agency,
    latitude,
    longitude
from {{ ref('stg_nyc_311') }}
where latitude is not null
  and longitude is not null
