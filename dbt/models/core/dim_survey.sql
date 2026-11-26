select
    survey_key::integer as survey_key,
    survey_name::text as survey_name,
    data_class::text as data_class,
    nps_minimum::integer as nps_minimum,
    nps_maximum::integer as nps_maximum,
    rating_minimum::integer as rating_minimum,
    rating_maximum::integer as rating_maximum
from {{ ref('survey') }}
