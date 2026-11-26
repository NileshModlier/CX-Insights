select
    rules.rule_id,
    rules.rule_name,
    rules.severity,
    rules.category,
    coalesce(found.exception_count, 0) as exception_count,
    case when coalesce(found.exception_count, 0) = 0 then 'pass' else 'fail' end as status,
    current_timestamp as tested_at
from {{ ref('dq_rule') }} as rules
left join (
    select rule_id, count(*) as exception_count
    from {{ ref('dq_exceptions') }}
    group by rule_id
) as found
    on found.rule_id = rules.rule_id
