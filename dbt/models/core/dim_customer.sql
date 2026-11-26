with versions as (
    select
        dbt_scd_id as customer_key,
        customer_id,
        country,
        first_invoice_at,
        country_observed_at,
        dbt_valid_from,
        dbt_valid_to,
        row_number() over (
            partition by customer_id
            order by dbt_valid_from, dbt_scd_id
        ) as version_number
    from {{ ref('customers_snapshot') }}
),
bounded as (
    select
        versions.*,
        case
            when version_number = 1 then first_invoice_at
            else country_observed_at
        end as effective_from,
        lead(country_observed_at) over (
            partition by customer_id
            order by dbt_valid_from, customer_key
        ) as next_country_observed_at
    from versions
)

select
    customer_key,
    customer_id,
    country,
    version_number,
    effective_from,
    coalesce(next_country_observed_at, timestamp '9999-12-31 00:00:00') as effective_to,
    dbt_valid_to is null as is_current,
    dbt_valid_from as snapshot_valid_from,
    dbt_valid_to as snapshot_valid_to
from bounded
