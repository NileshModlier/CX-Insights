select
    response_id,
    load_id,
    theme_code,
    confidence,
    review_status,
    review_reason,
    prompt_a_theme,
    prompt_b_theme,
    prompt_a_confidence,
    prompt_b_confidence,
    model_name
from {{ ref('raw_comment_classification') }}
