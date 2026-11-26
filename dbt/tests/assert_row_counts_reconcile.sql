{{ config(severity='error', tags=['dq_error']) }}

select rule_id, source_relation, entity_key, detail
from {{ ref('dq_exceptions') }}
where rule_id = 'row_count_mismatch'
