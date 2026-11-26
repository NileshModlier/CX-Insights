select
    response_id::text as response_id,
    load_id,
    theme_code::text as theme_code,
    confidence::numeric(6, 5) as confidence,
    review_status::text as review_status,
    review_reason::text as review_reason,
    prompt_a_theme::text as prompt_a_theme,
    prompt_b_theme::text as prompt_b_theme,
    prompt_a_confidence::numeric(6, 5) as prompt_a_confidence,
    prompt_b_confidence::numeric(6, 5) as prompt_b_confidence,
    model_name::text as model_name
from {{ source('landing', 'comment_classification') }}
