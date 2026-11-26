with context as (
    select distinct on (scores.customer_id, scores.score_date, scores.model_name)
        scores.customer_id,
        scores.score_date,
        scores.model_name,
        touchpoints.touchpoint_name,
        themes.theme_code
    from {{ ref('fact_churn_score') }} as scores
    inner join {{ ref('fact_survey_response') }} as responses
        on responses.customer_id = scores.customer_id
        and responses.start_date <= scores.score_date
    inner join {{ ref('dim_touchpoint') }} as touchpoints
        on touchpoints.touchpoint_key = responses.touchpoint_key
    left join {{ ref('fact_comment_theme') }} as comments
        on comments.response_id = responses.response_id
    left join {{ ref('dim_theme') }} as themes
        on themes.theme_key = comments.theme_key
    order by
        scores.customer_id,
        scores.score_date,
        scores.model_name,
        responses.start_date desc
)

select
    scores.customer_id,
    scores.score_date,
    to_char(scores.score_date, 'YYYY-MM') as score_month,
    scores.model_name,
    coalesce(customers.country, 'Unknown') as country,
    coalesce(context.touchpoint_name, 'Unknown') as touchpoint,
    coalesce(context.theme_code, 'unknown') as theme,
    case
        when scores.latest_nps is null then 'Unscored'
        when scores.latest_nps >= 9 then 'Promoter'
        when scores.latest_nps >= 7 then 'Passive'
        else 'Detractor'
    end as customer_segment,
    scores.churn_probability,
    scores.recency_days,
    scores.frequency,
    scores.monetary_value,
    scores.cancellation_rate,
    scores.latest_nps,
    scores.latest_csat,
    scores.detractor_flag,
    scores.negative_theme_count
from {{ ref('fact_churn_score') }} as scores
left join {{ ref('dim_customer') }} as customers
    on customers.customer_key = scores.customer_key
left join context
    on context.customer_id = scores.customer_id
    and context.score_date = scores.score_date
    and context.model_name = scores.model_name
