select * from {{ ref('mart_executive_summary') }}
where healthy_containers + at_risk_containers + critical_containers <> active_containers