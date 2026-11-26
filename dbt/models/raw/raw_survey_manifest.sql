select
    response_id::text as response_id,
    load_id,
    customer_id::text as customer_id,
    invoice::text as invoice,
    theme::text as theme,
    sentiment::text as sentiment,
    comment_present::boolean as comment_present,
    feature_cutoff::timestamp as feature_cutoff,
    future_invoices_excluded::text as future_invoices_excluded,
    seed::integer as seed
from {{ source('landing', 'survey_manifest') }}
