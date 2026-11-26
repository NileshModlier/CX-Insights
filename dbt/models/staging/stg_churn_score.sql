select
    customer_id,
    score_date,
    model_name,
    recency_days,
    frequency,
    monetary_value,
    cancellation_rate,
    latest_nps,
    latest_csat,
    detractor_flag,
    negative_theme_count,
    churn_probability,
    load_id
from {{ ref('raw_churn_score') }}
