select * from {{ ref('mart_arbitrage_recommendations') }}
where not is_feasible
   or net_benefit_inr < {{ var('min_benefit_inr') }}
   or alternative_market = current_destination