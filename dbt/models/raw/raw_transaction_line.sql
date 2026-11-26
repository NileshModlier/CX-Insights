select
    line_hash,
    load_id,
    invoice::text as invoice,
    stock_code::text as stock_code,
    description::text as description,
    quantity::integer as quantity,
    invoice_date::timestamp as invoice_date,
    price::numeric(18, 6) as price,
    customer_id::text as customer_id,
    country::text as country
from {{ source('landing', 'transaction_line') }}
