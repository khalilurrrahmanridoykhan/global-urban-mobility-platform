-- borough is upper-cased to match the 311 Gold marts (NYC 311 data ships
-- boroughs as "MANHATTAN" etc.) so the dashboard's Borough filter, which is
-- shared across both taxi and 311 charts, matches rows in each the same way.
select
    location_id,
    zone,
    upper(borough) as borough,
    the_geom_json
from {{ ref('stg_taxi_zones') }}
