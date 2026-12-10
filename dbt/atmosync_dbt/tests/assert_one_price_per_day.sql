select price_date, market, commodity, count(*) as n
from {{ ref('stg_commodity_prices') }}
group by 1, 2, 3
having count(*) > 1