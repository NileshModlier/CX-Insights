select manifest.response_id
from {{ ref('stg_survey_manifest') }} as manifest
left join {{ ref('fact_comment_theme') }} as themed
    on themed.response_id = manifest.response_id
left join {{ ref('dim_theme') }} as theme
    on theme.theme_key = themed.theme_key
where themed.seed_theme_code is distinct from manifest.theme
    or themed.sentiment is distinct from manifest.sentiment
    or themed.comment_present is distinct from manifest.comment_present
    or (
        themed.review_status = 'accepted'
        and (
            theme.theme_code is null
            or themed.confidence < 0.6
            or themed.review_reason is not null
            or themed.prompt_a_theme is null
            or themed.prompt_a_theme is distinct from themed.prompt_b_theme
        )
    )
    or (
        themed.review_status = 'pending_review'
        and themed.review_reason is null
    )
    or (
        themed.review_reason = 'prompt_disagreement'
        and (
            themed.prompt_a_theme is null
            or themed.prompt_b_theme is null
            or themed.prompt_a_theme = themed.prompt_b_theme
        )
    )
    or (
        themed.review_reason = 'low_confidence'
        and themed.confidence >= 0.6
    )
    or (
        themed.review_reason = 'invalid_schema'
        and themed.theme_key is not null
    )
