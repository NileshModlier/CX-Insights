select
    responses.response_id,
    responses.customer_id,
    coalesce(customers.country, 'Unknown') as country,
    touchpoints.touchpoint_name as touchpoint,
    dates.full_date as survey_date,
    to_char(dates.full_date, 'YYYY-MM') as survey_month,
    coalesce(themes.theme_code, 'unknown') as theme,
    coalesce(themes.theme_name, 'Unknown') as theme_name,
    case
        when responses.nps >= 9 then 'Promoter'
        when responses.nps >= 7 then 'Passive'
        else 'Detractor'
    end as customer_segment,
    responses.nps,
    responses.csat,
    responses.delivery_rating,
    responses.product_quality,
    responses.value_for_money,
    responses.support_quality,
    responses.website_experience,
    comments.sentiment,
    comments.review_status,
    responses.has_comment
from {{ ref('fact_survey_response') }} as responses
left join {{ ref('dim_customer') }} as customers
    on customers.customer_key = responses.customer_key
inner join {{ ref('dim_touchpoint') }} as touchpoints
    on touchpoints.touchpoint_key = responses.touchpoint_key
inner join {{ ref('dim_date') }} as dates
    on dates.date_key = responses.date_key
left join {{ ref('fact_comment_theme') }} as comments
    on comments.response_id = responses.response_id
left join {{ ref('dim_theme') }} as themes
    on themes.theme_key = comments.theme_key
