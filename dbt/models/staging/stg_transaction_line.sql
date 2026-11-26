select
    line_hash,
    load_id,
    invoice,
    coalesce(nullif(stock_code, ''), 'UNKNOWN') as stock_code,
    coalesce(nullif(trim(description), ''), 'Unknown') as description,
    quantity,
    invoice_date,
    price as unit_price,
    nullif(customer_id, '') as customer_id,
    coalesce(nullif(trim(country), ''), 'Unknown') as country,
    (left(invoice, 1) = 'C' or quantity < 0) as is_cancellation,
    (quantity * price)::numeric(18, 6) as line_revenue
from {{ ref('raw_transaction_line') }}
