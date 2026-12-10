select * from {{ ref('stg_telemetry') }}
where temperature_c not between -30 and 60
   or humidity_pct not between 0 and 100
   or vibration_g < 0