select response_id
from {{ ref('fact_survey_response') }}
where nps not between 0 and 10
    or csat not between 1 and 5
    or delivery_rating not between 1 and 5
    or product_quality not between 1 and 5
    or value_for_money not between 1 and 5
    or support_quality not between 1 and 5
    or website_experience not between 1 and 5
