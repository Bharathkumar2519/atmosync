with h as (
    select * from {{ ref('mart_container_health') }} where is_active
),

r as (
    select * from {{ ref('mart_arbitrage_recommendations') }}
)

select
    (select count(*) from h) as active_containers,
    (select count_if(risk_status = 'HEALTHY') from h) as healthy_containers,
    (select count_if(risk_status = 'AT_RISK') from h) as at_risk_containers,
    (select count_if(risk_status = 'CRITICAL') from h) as critical_containers,
    (select count(*) from r) as rerouting_opportunities,
    coalesce((select sum(net_benefit_inr) from r where is_spoilage_driven), 0) as spoilage_driven_benefit_inr,
    coalesce((select sum(net_benefit_inr) from r), 0) as total_potential_benefit_inr,
    (select max(last_event_ts) from h) as data_as_of_ts