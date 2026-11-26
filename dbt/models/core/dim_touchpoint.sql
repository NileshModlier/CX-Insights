select
    touchpoint_key::integer as touchpoint_key,
    touchpoint_name::text as touchpoint_name
from {{ ref('touchpoint') }}
