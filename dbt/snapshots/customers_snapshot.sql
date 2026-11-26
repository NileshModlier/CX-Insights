{% snapshot customers_snapshot %}

{{
    config(
        target_schema='snapshots',
        unique_key='customer_id',
        strategy='check',
        check_cols=['country'],
        invalidate_hard_deletes=false
    )
}}

select
    customer_id,
    country,
    country_observed_at,
    first_invoice_at
from {{ ref('stg_customer') }}

{% endsnapshot %}
