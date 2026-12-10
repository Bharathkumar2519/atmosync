{% macro quality_price_factor(q) -%}
case
    when {{ q }} < {{ var('min_sellable_quality_pct') }} then {{ var('salvage_factor') }}
    else 0.5 + 0.5 * ({{ q }} - {{ var('min_sellable_quality_pct') }}) / (100.0 - {{ var('min_sellable_quality_pct') }})
end
{%- endmacro %}