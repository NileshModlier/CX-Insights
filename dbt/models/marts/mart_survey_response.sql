select
    responses.response_id,
    responses.customer_id,
    customers.country as customer_country_at_survey,
    customers.version_number as customer_version,
    surveys.survey_name,
    touchpoints.touchpoint_name,
    dates.full_date as survey_date,
    responses.nps,
    responses.csat,
    responses.delivery_rating,
    responses.product_quality,
    responses.value_for_money,
    responses.support_quality,
    responses.website_experience,
    responses.has_comment,
    themes.theme_code,
    themes.theme_name,
    comments.sentiment,
    responses.invoice as focal_invoice
from {{ ref('fact_survey_response') }} as responses
left join {{ ref('dim_customer') }} as customers
    on customers.customer_key = responses.customer_key
inner join {{ ref('dim_survey') }} as surveys
    on surveys.survey_key = responses.survey_key
inner join {{ ref('dim_touchpoint') }} as touchpoints
    on touchpoints.touchpoint_key = responses.touchpoint_key
inner join {{ ref('dim_date') }} as dates
    on dates.date_key = responses.date_key
left join {{ ref('fact_comment_theme') }} as comments
    on comments.response_id = responses.response_id
left join {{ ref('dim_theme') }} as themes
    on themes.theme_key = comments.theme_key
