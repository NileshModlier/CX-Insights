select
    response_id,
    comment_text,
    seed_theme_code,
    theme_key,
    prompt_a_theme,
    prompt_b_theme,
    prompt_a_confidence,
    prompt_b_confidence,
    confidence,
    review_reason
from {{ ref('fact_comment_theme') }}
where review_status = 'pending_review'
