-- Theme and sentiment are the seeds written by the M1 generator.
-- They are not inferred from the comment text.
select
    response_id,
    load_id,
    customer_id,
    invoice,
    theme,
    sentiment,
    comment_present,
    feature_cutoff,
    future_invoices_excluded,
    seed
from {{ ref('raw_survey_manifest') }}
