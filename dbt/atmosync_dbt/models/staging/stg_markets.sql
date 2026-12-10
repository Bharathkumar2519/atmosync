select market, latitude, longitude
from {{ ref('markets') }}