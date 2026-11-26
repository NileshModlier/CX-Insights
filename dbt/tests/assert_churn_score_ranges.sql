select customer_id, model_name, churn_probability
from {{ ref('fact_churn_score') }}
where churn_probability < 0
    or churn_probability > 1
    or recency_days < 0
    or frequency < 1
    or cancellation_rate < 0
    or cancellation_rate > 1
    or detractor_flag not in (0, 1)
    or negative_theme_count < 0
    or (latest_nps is not null and latest_nps not between 0 and 10)
    or (latest_csat is not null and latest_csat not between 1 and 5)
    or (detractor_flag = 1 and (latest_nps is null or latest_nps > 6))
    or (latest_nps is not null and latest_nps <= 6 and detractor_flag = 0)
