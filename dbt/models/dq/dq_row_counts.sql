select
    entity_name,
    source_count,
    target_count,
    source_count - target_count as difference,
    case when source_count = target_count then 'pass' else 'fail' end as status
from (
    select
        'sales_line' as entity_name,
        (select count(*) from {{ source('landing', 'transaction_line') }}) as source_count,
        (select count(*) from {{ ref('fact_sales_line') }}) as target_count
    union all
    select
        'survey_response',
        (select count(*) from {{ source('landing', 'survey_response') }}),
        (select count(*) from {{ ref('fact_survey_response') }})
    union all
    select
        'comment_theme',
        (select count(*) from {{ source('landing', 'survey_manifest') }}),
        (select count(*) from {{ ref('fact_comment_theme') }})
) as counts
