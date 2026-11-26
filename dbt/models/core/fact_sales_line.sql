{{
    config(
        materialized='incremental',
        unique_key='line_hash',
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

with lines as (
    select *
    from {{ ref('stg_transaction_line') }}
    {% if is_incremental() %}
    where load_id > (select coalesce(max(load_id), 0) from {{ this }})
    {% endif %}
)

select
    lines.line_hash,
    lines.load_id,
    lines.invoice,
    lines.invoice_date,
    customers.customer_key,
    products.product_key,
    dates.date_key,
    lines.customer_id,
    lines.stock_code,
    lines.quantity,
    lines.unit_price,
    lines.line_revenue,
    lines.is_cancellation
from lines
inner join {{ ref('dim_product') }} as products
    on products.stock_code = lines.stock_code
inner join {{ ref('dim_date') }} as dates
    on dates.full_date = lines.invoice_date::date
left join {{ ref('dim_customer') }} as customers
    on customers.customer_id = lines.customer_id
    and lines.invoice_date >= customers.effective_from
    and lines.invoice_date < customers.effective_to
