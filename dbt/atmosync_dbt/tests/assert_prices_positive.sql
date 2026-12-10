select * from {{ ref('stg_commodity_prices') }}
where price_inr_per_kg <= 0