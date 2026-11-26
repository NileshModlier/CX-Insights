select customer_id, model_name
from {{ ref('mart_bi_churn') }}
where latest_nps is null
    and (
        customer_segment is distinct from 'Unscored'
        or theme is distinct from 'unknown'
        or touchpoint is distinct from 'Unknown'
    )
