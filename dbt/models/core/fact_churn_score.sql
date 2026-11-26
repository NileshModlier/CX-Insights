{{
    config(
        materialized='incremental',
        unique_key=['customer_id', 'score_date', 'model_name'],
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

with scores as (
    select *
    from {{ ref('stg_churn_score') }}
    {% if is_incremental() %}
    where load_id > (select coalesce(max(load_id), 0) from {{ this }})
    {% endif %}
)

select
    scores.customer_id,
    scores.score_date,
    scores.model_name,
    customers.customer_key,
    scores.recency_days,
    scores.frequency,
    scores.monetary_value,
    scores.cancellation_rate,
    scores.latest_nps,
    scores.latest_csat,
    scores.detractor_flag,
    scores.negative_theme_count,
    scores.churn_probability,
    scores.load_id
from scores
left join {{ ref('dim_customer') }} as customers
    on customers.customer_id = scores.customer_id
    and scores.score_date >= customers.effective_from
    and scores.score_date < customers.effective_to
