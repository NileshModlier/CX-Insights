{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        on_schema_change='append_new_columns'
    )
}}

select
    '{{ invocation_id }}'::text as dq_run_id,
    current_timestamp as recorded_at,
    count(*) filter (where severity = 'ERROR' and status = 'fail') as error_count,
    count(*) filter (where severity = 'WARN' and status = 'fail') as warn_count,
    case
        when count(*) filter (where severity = 'ERROR' and status = 'fail') > 0 then 'ERROR'
        when count(*) filter (where severity = 'WARN' and status = 'fail') > 0 then 'WARN'
        else 'PASS'
    end as alert_level
from {{ ref('dq_results') }}
{% if is_incremental() %}
where '{{ invocation_id }}' not in (select dq_run_id from {{ this }})
{% endif %}
