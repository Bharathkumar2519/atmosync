select * from {{ ref('mart_container_health') }}
where hours_to_spoilage < 0 or transit_hours_remaining < 0