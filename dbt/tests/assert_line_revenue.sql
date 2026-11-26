select line_hash
from {{ ref('fact_sales_line') }}
where line_revenue is distinct from (quantity * unit_price)::numeric(18, 6)
