-- One row per event_id: dedupes defensively (the loader already MERGEs) and drops out-of-range rows.
select
    event_id,
    upper(trim(container_id))      as container_id,
    event_ts,
    temperature_c,
    humidity_pct,
    vibration_g,
    latitude,
    longitude,
    lower(trim(commodity))         as commodity,
    trim(origin_market)            as origin_market,
    trim(destination_market)       as destination_market,
    ingested_at
from {{ source('raw', 'raw_telemetry') }}
where temperature_c between -30 and 60
  and humidity_pct between 0 and 100
  and vibration_g >= 0
qualify row_number() over (partition by event_id order by ingested_at desc) = 1