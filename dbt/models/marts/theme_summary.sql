select
    themes.theme_code,
    themes.theme_name,
    count(facts.response_id) filter (where facts.review_status = 'accepted') as accepted_count,
    count(facts.response_id) filter (where facts.review_status = 'pending_review') as pending_review_count,
    avg(facts.confidence) filter (where facts.review_status = 'accepted') as mean_accepted_confidence
from {{ ref('dim_theme') }} as themes
left join {{ ref('fact_comment_theme') }} as facts
    on facts.theme_key = themes.theme_key
group by themes.theme_code, themes.theme_name
