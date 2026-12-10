-- Latest SYNTHETIC price per commodity and market, versus the all-market average for that day.
select
    commodity,
    market,
    price_date,
    price_inr_per_kg,
    avg(price_inr_per_kg) over (partition by commodity) as commodity_avg_price_inr_per_kg,
    price_inr_per_kg - avg(price_inr_per_kg) over (partition by commodity) as vs_avg_inr_per_kg
from {{ ref('stg_commodity_prices') }}
where price_date = (select max(price_date) from {{ ref('stg_commodity_prices') }})