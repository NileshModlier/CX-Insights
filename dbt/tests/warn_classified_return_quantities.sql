{{ config(severity='warn', tags=['dq_warn']) }}

select rule_id, source_relation, entity_key, detail
from {{ ref('dq_exceptions') }}
where rule_id = 'classified_return'
