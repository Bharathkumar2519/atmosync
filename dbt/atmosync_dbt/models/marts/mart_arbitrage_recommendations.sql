-- Best feasible rerouting per container (highest net benefit above the minimum threshold).
select *
from {{ ref('mart_arbitrage_candidates') }}
where is_feasible
  and net_benefit_inr >= {{ var('min_benefit_inr') }}
qualify row_number() over (partition by container_id order by net_benefit_inr desc) = 1