-- Per-reading spoilage model. SYNTHETIC inputs, documented assumptions (see dbt_project.yml vars).
with t as (
    select * from {{ ref('stg_telemetry') }}
),

specs as (
    select * from {{ ref('stg_commodity_specs') }}
),

markets as (
    select * from {{ ref('stg_markets') }}
),

lagged as (
    select
        t.*,
        lag(event_ts)           over (partition by container_id order by event_ts) as prev_event_ts,
        lag(commodity)          over (partition by container_id order by event_ts) as prev_commodity,
        lag(origin_market)      over (partition by container_id order by event_ts) as prev_origin,
        lag(destination_market) over (partition by container_id order by event_ts) as prev_destination
    from t
),

trips as (
    select
        *,
        case
            when prev_event_ts is null then 1
            when prev_commodity != commodity
              or prev_origin != origin_market
              or prev_destination != destination_market then 1
            when datediff('minute', prev_event_ts, event_ts) > {{ var('trip_gap_minutes') }} then 1
            else 0
        end as is_trip_start
    from lagged
),

sequenced as (
    select
        *,
        sum(is_trip_start) over (
            partition by container_id order by event_ts
            rows between unbounded preceding and current row
        ) as trip_seq
    from trips
),

enriched as (
    select
        s.*,
        sp.temp_min_c,
        sp.temp_max_c,
        sp.humidity_min_pct,
        sp.humidity_max_pct,
        sp.shelf_life_days,
        sp.q10,
        m.latitude  as dest_latitude,
        m.longitude as dest_longitude,
        (sp.temp_min_c + sp.temp_max_c) / 2.0 as temp_ref_c,
        case
            when s.is_trip_start = 1 then 0.0
            else datediff('second', s.prev_event_ts, s.event_ts) / 3600.0
        end as dt_hours
    from sequenced s
    join specs sp on s.commodity = sp.commodity
    join markets m on s.destination_market = m.market
),

rates as (
    select
        *,
        greatest(temp_min_c - temperature_c, temperature_c - temp_max_c, 0) as temp_deviation_c,
        greatest(humidity_min_pct - humidity_pct, humidity_pct - humidity_max_pct, 0) as humidity_deviation_pct,
        case
            when temperature_c >= temp_ref_c then power(q10, (temperature_c - temp_ref_c) / 10.0)
            when temperature_c < temp_min_c then 1 + 0.25 * (temp_min_c - temperature_c)
            else 1.0
        end as temp_multiplier,
        100.0 / (shelf_life_days * 24.0) as base_loss_pct_per_hour,
        iff(vibration_g >= {{ var('shock_g_threshold') }}, 1, 0) as is_shock
    from enriched
),

multiplied as (
    select
        *,
        temp_multiplier * (1 + 0.02 * humidity_deviation_pct) as rate_multiplier
    from rates
),

cumulative as (
    select
        *,
        sum(dt_hours * base_loss_pct_per_hour * rate_multiplier + is_shock * {{ var('shock_loss_pct') }}) over (
            partition by container_id, trip_seq order by event_ts
            rows between unbounded preceding and current row
        ) as cumulative_loss_pct,
        avg(rate_multiplier) over (
            partition by container_id, trip_seq order by event_ts
            rows between 5 preceding and current row
        ) as rate_multiplier_proj,
        sum(is_shock) over (
            partition by container_id, trip_seq order by event_ts
            rows between 11 preceding and current row
        ) as shocks_recent
    from multiplied
),

projected as (
    select
        *,
        greatest(0.0, 100.0 - cumulative_loss_pct) as quality_remaining_pct,
        haversine(latitude, longitude, dest_latitude, dest_longitude) * {{ var('road_factor') }} as distance_to_destination_km
    from cumulative
),

timed as (
    select
        *,
        distance_to_destination_km / {{ var('avg_speed_kmh') }} as transit_hours_remaining,
        greatest(0.0, quality_remaining_pct - {{ var('min_sellable_quality_pct') }})
            / (base_loss_pct_per_hour * rate_multiplier_proj) as hours_to_spoilage
    from projected
),

scored as (
    select
        *,
        least(40.0, temp_deviation_c * 8.0)         as score_temperature,
        least(10.0, humidity_deviation_pct * 1.0)   as score_humidity,
        least(10.0, shocks_recent * 5.0)            as score_vibration,
        least(20.0, (100.0 - quality_remaining_pct) * 0.2) as score_quality,
        case
            when transit_hours_remaining < 0.5 then 0.0
            when hours_to_spoilage / nullif(transit_hours_remaining, 0) < 1.0 then 40.0
            when hours_to_spoilage / nullif(transit_hours_remaining, 0) < 1.5 then 25.0
            when hours_to_spoilage / nullif(transit_hours_remaining, 0) < 3.0 then 10.0
            else 0.0
        end as score_time
    from timed
),

totalled as (
    select
        *,
        least(100.0, score_temperature + score_humidity + score_vibration + score_quality + score_time) as risk_score
    from scored
)

select
    event_id,
    container_id,
    event_ts,
    trip_seq,
    is_trip_start,
    commodity,
    origin_market,
    destination_market,
    temperature_c,
    humidity_pct,
    vibration_g,
    latitude,
    longitude,
    temp_deviation_c,
    humidity_deviation_pct,
    rate_multiplier,
    rate_multiplier_proj,
    base_loss_pct_per_hour,
    quality_remaining_pct,
    hours_to_spoilage,
    distance_to_destination_km,
    transit_hours_remaining,
    shocks_recent,
    score_temperature,
    score_humidity,
    score_vibration,
    score_quality,
    score_time,
    risk_score,
    case
        when risk_score >= {{ var('critical_score') }}
          or (transit_hours_remaining >= 0.5 and hours_to_spoilage < transit_hours_remaining)
          or quality_remaining_pct <= {{ var('min_sellable_quality_pct') }} then 'CRITICAL'
        when risk_score >= {{ var('at_risk_score') }} then 'AT_RISK'
        else 'HEALTHY'
    end as risk_status
from totalled