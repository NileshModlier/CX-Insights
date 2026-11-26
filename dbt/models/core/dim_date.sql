with observed as (
    select invoice_date as observed_at
    from {{ ref('stg_transaction_line') }}
    union all
    select start_date
    from {{ ref('stg_survey_response') }}
    union all
    select recorded_date
    from {{ ref('stg_survey_response') }}
),
bounds as (
    select
        coalesce(least(date '2009-01-01', min(observed_at)::date), date '2009-01-01') as start_date,
        coalesce(greatest(date '2012-12-31', max(observed_at)::date), date '2012-12-31') as end_date
    from observed
),
spine as (
    select generate_series(start_date, end_date, interval '1 day')::date as full_date
    from bounds
)

select
    to_char(full_date, 'YYYYMMDD')::integer as date_key,
    full_date,
    extract(year from full_date)::integer as calendar_year,
    extract(quarter from full_date)::integer as calendar_quarter,
    extract(month from full_date)::integer as calendar_month,
    trim(to_char(full_date, 'Month')) as month_name,
    extract(day from full_date)::integer as day_of_month,
    extract(isodow from full_date)::integer as iso_day_of_week,
    trim(to_char(full_date, 'Day')) as day_name,
    extract(isodow from full_date) in (6, 7) as is_weekend
from spine
