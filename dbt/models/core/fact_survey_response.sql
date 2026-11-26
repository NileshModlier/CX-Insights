{{
    config(
        materialized='incremental',
        unique_key='response_id',
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

with responses as (
    select *
    from {{ ref('stg_survey_response') }}
    {% if is_incremental() %}
    where load_id > (select coalesce(max(load_id), 0) from {{ this }})
    {% endif %}
)

select
    responses.response_id,
    responses.load_id,
    surveys.survey_key,
    customers.customer_key,
    touchpoints.touchpoint_key,
    dates.date_key,
    responses.customer_id,
    responses.invoice,
    responses.order_date,
    responses.start_date,
    responses.end_date,
    responses.recorded_date,
    responses.nps,
    responses.csat,
    responses.delivery_rating,
    responses.product_quality,
    responses.value_for_money,
    responses.support_quality,
    responses.website_experience,
    responses.touchpoint,
    responses.comment_text,
    responses.has_comment,
    responses.duration_seconds,
    responses.distribution_channel,
    responses.data_class
from responses
inner join {{ ref('dim_survey') }} as surveys
    on surveys.survey_name = 'Customer Satisfaction Survey'
inner join {{ ref('dim_touchpoint') }} as touchpoints
    on touchpoints.touchpoint_name = responses.touchpoint
inner join {{ ref('dim_date') }} as dates
    on dates.full_date = responses.start_date::date
left join {{ ref('dim_customer') }} as customers
    on customers.customer_id = responses.customer_id
    and responses.start_date >= customers.effective_from
    and responses.start_date < customers.effective_to
