select
    theme_key::integer as theme_key,
    theme_code::text as theme_code,
    theme_name::text as theme_name
from {{ ref('theme') }}
