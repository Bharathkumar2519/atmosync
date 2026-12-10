-- One SYNTHETIC price per (date, market, commodity), latest load wins.
select
    price_date,
    trim(market)                   as market,
    lower(trim(commodity))         as commodity,
    price_inr_per_kg,
    loaded_at
from {{ source('raw', 'raw_commodity_prices') }}
where price_inr_per_kg > 0
qualify row_number() over (
    partition by price_date, trim(market), lower(trim(commodity)) order by loaded_at desc
) = 1