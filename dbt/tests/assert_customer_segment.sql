select response_id
from {{ ref('mart_bi_survey') }}
where (nps >= 9 and customer_segment is distinct from 'Promoter')
    or (nps between 7 and 8 and customer_segment is distinct from 'Passive')
    or (nps <= 6 and customer_segment is distinct from 'Detractor')
