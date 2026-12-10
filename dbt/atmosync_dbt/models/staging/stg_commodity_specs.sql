select
    commodity,
    temp_min_c,
    temp_max_c,
    humidity_min_pct,
    humidity_max_pct,
    shelf_life_days,
    q10
from {{ ref('commodity_specs') }}