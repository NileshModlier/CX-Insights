select response_id from {{ ref('fact_survey_response') }}
except
select response_id from {{ ref('stg_survey_response') }}

union all

select response_id from {{ ref('stg_survey_response') }}
except
select response_id from {{ ref('fact_survey_response') }}
