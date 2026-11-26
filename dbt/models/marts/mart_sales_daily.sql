select
    dates.full_date,
    dates.calendar_year,
    dates.calendar_month,
    count(*)::integer as line_count,
    sum(sales.quantity)::integer as quantity,
    sum(sales.line_revenue)::numeric(18, 6) as revenue
from {{ ref('fact_sales_line') }} as sales
inner join {{ ref('dim_date') }} as dates
    on dates.date_key = sales.date_key
group by
    dates.full_date,
    dates.calendar_year,
    dates.calendar_month
