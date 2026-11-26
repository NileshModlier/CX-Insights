select earlier.customer_id
from {{ ref('dim_customer') }} as earlier
inner join {{ ref('dim_customer') }} as later
    on later.customer_id = earlier.customer_id
    and later.customer_key <> earlier.customer_key
    and earlier.effective_from < later.effective_to
    and later.effective_from < earlier.effective_to
