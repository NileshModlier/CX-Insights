select
    customer_id::text as customer_id,
    score_date::timestamp as score_date,
    model_name::text as model_name,
    recency_days::integer as recency_days,
    frequency::integer as frequency,
    monetary_value::numeric(18, 2) as monetary_value,
    cancellation_rate::numeric(10, 6) as cancellation_rate,
    latest_nps::integer as latest_nps,
    latest_csat::integer as latest_csat,
    detractor_flag::integer as detractor_flag,
    negative_theme_count::integer as negative_theme_count,
    churn_probability::numeric(10, 6) as churn_probability,
    load_id
from {{ source('landing', 'churn_score') }}
