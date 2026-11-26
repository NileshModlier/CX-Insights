with lines as (
    select
        customer_id,
        country,
        invoice_date,
        invoice
    from {{ ref('stg_transaction_line') }}
    where customer_id is not null
),
ranked as (
    select
        customer_id,
        country,
        invoice_date as country_observed_at,
        row_number() over (
            partition by customer_id
            order by invoice_date desc, invoice desc
        ) as recency
    from lines
),
first_seen as (
    select
        customer_id,
        min(invoice_date) as first_invoice_at
    from lines
    group by 1
)

select
    ranked.customer_id,
    ranked.country,
    ranked.country_observed_at,
    first_seen.first_invoice_at
from ranked
inner join first_seen
    on first_seen.customer_id = ranked.customer_id
where ranked.recency = 1
