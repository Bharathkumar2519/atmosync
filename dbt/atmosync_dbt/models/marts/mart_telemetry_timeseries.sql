select
    container_id,
    event_ts,
    commodity,
    temperature_c,
    humidity_pct,
    vibration_g,
    quality_remaining_pct,
    hours_to_spoilage,
    risk_score,
    risk_status
from {{ ref('int_spoilage_readings') }}