select customer_id, score_date, model_name
from {{ ref('fact_churn_score') }}
group by 1, 2, 3
having count(*) > 1
