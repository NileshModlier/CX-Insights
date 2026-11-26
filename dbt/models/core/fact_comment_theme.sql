{{
    config(
        materialized='incremental',
        unique_key='response_id',
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

with classified as (
    select *
    from {{ ref('stg_comment_classification') }}
    {% if is_incremental() %}
    where load_id > (select coalesce(max(load_id), 0) from {{ this }})
    {% endif %}
)

select
    classified.response_id,
    classified.load_id,
    responses.customer_key,
    themes.theme_key,
    responses.date_key,
    manifest.theme as seed_theme_code,
    manifest.sentiment,
    manifest.comment_present,
    responses.comment_text,
    classified.confidence,
    classified.review_status,
    classified.review_reason,
    classified.prompt_a_theme,
    classified.prompt_b_theme,
    classified.prompt_a_confidence,
    classified.prompt_b_confidence,
    classified.model_name
from classified
inner join {{ ref('fact_survey_response') }} as responses
    on responses.response_id = classified.response_id
inner join {{ ref('stg_survey_manifest') }} as manifest
    on manifest.response_id = classified.response_id
left join {{ ref('dim_theme') }} as themes
    on themes.theme_code = classified.theme_code
