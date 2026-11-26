with ranked as (
    select
        stock_code,
        description,
        row_number() over (
            partition by stock_code
            order by invoice_date desc, line_hash desc
        ) as recency
    from {{ ref('stg_transaction_line') }}
)

select
    md5(stock_code) as product_key,
    stock_code,
    description as product_name
from ranked
where recency = 1
