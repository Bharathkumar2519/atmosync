-- One row per container: latest reading, risk status, time-to-spoilage. "Active" = within the active window
-- of the newest reading in the fleet (the data uses a SIMULATED clock, so now() is not used).
with latest as (
    select *
    from {{ ref('int_spoilage_readings') }}
    qualify row_number() over (partition by container_id order by event_ts desc) = 1
),

bounds as (
    select max(event_ts) as fleet_latest_ts from latest
)

select
    l.container_id,
    l.commodity,
    l.origin_market,
    l.destination_market,
    l.event_ts as last_event_ts,
    l.temperature_c,
    l.humidity_pct,
    l.vibration_g,
    l.latitude,
    l.longitude,
    l.quality_remaining_pct,
    l.hours_to_spoilage,
    l.transit_hours_remaining,
    l.distance_to_destination_km,
    l.base_loss_pct_per_hour,
    l.rate_multiplier_proj,
    l.score_temperature,
    l.score_humidity,
    l.score_vibration,
    l.score_quality,
    l.score_time,
    l.risk_score,
    l.risk_status,
    datediff('minute', l.event_ts, b.fleet_latest_ts) <= {{ var('active_window_minutes') }} as is_active
from latest l
cross join bounds b