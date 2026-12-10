select * from {{ ref('int_spoilage_readings') }}
where quality_remaining_pct < 0 or quality_remaining_pct > 100