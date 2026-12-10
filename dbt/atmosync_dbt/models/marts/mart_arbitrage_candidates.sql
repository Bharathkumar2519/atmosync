-- Every active container x every alternative market. SYNTHETIC prices and cost assumptions.
-- Projection assumes the container's current projected degradation rate persists until arrival.
with c as (
    select * from {{ ref('mart_container_health') }} where is_active
),

prices as (
    select commodity, market, price_inr_per_kg
    from {{ ref('stg_commodity_prices') }}
    qualify row_number() over (partition by commodity, market order by price_date desc) = 1
),

markets as (
    select * from {{ ref('stg_markets') }}
),

pairs as (
    select
        c.*,
        m.market    as alt_market,
        m.latitude  as alt_latitude,
        m.longitude as alt_longitude
    from c
    join markets m on m.market <> c.destination_market
),

priced as (
    select
        p.*,
        pd.price_inr_per_kg as price_destination_inr_per_kg,
        pa.price_inr_per_kg as price_alt_inr_per_kg,
        haversine(p.latitude, p.longitude, p.alt_latitude, p.alt_longitude) * {{ var('road_factor') }} as distance_to_alt_km
    from pairs p
    join prices pd on pd.commodity = p.commodity and pd.market = p.destination_market
    join prices pa on pa.commodity = p.commodity and pa.market = p.alt_market
),

timed as (
    select
        *,
        distance_to_alt_km / {{ var('avg_speed_kmh') }} as transit_hours_alt
    from priced
),

valued as (
    select
        *,
        greatest(0.0, quality_remaining_pct - transit_hours_remaining * base_loss_pct_per_hour * rate_multiplier_proj) as quality_at_destination_pct,
        greatest(0.0, quality_remaining_pct - transit_hours_alt * base_loss_pct_per_hour * rate_multiplier_proj) as quality_at_alt_pct,
        (distance_to_alt_km - distance_to_destination_km)
            * {{ var('transport_cost_inr_per_tonne_km') }} * ({{ var('payload_kg') }} / 1000.0) as extra_transport_cost_inr
    from timed
),

computed as (
    select
        *,
        {{ var('payload_kg') }} * price_destination_inr_per_kg * {{ quality_price_factor('quality_at_destination_pct') }} as value_if_continue_inr,
        {{ var('payload_kg') }} * price_alt_inr_per_kg * {{ quality_price_factor('quality_at_alt_pct') }} as value_if_reroute_inr
    from valued
)

select
    container_id,
    commodity,
    risk_status,
    risk_score,
    (risk_status <> 'HEALTHY') as is_spoilage_driven,
    destination_market as current_destination,
    alt_market as alternative_market,
    price_destination_inr_per_kg,
    price_alt_inr_per_kg,
    distance_to_destination_km,
    distance_to_alt_km,
    transit_hours_remaining as transit_hours_current,
    transit_hours_alt,
    hours_to_spoilage,
    quality_remaining_pct,
    quality_at_destination_pct,
    quality_at_alt_pct,
    value_if_continue_inr,
    value_if_reroute_inr,
    extra_transport_cost_inr,
    round(value_if_reroute_inr - value_if_continue_inr - extra_transport_cost_inr, 2) as net_benefit_inr,
    (hours_to_spoilage >= transit_hours_alt * {{ var('feasibility_margin') }}) as is_feasible
from computed