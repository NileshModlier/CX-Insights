with future_dates as (
    select
        'future_date' as rule_id,
        'fact_sales_line' as source_relation,
        line_hash::text as entity_key,
        'invoice_date ' || invoice_date::text as detail
    from {{ ref('fact_sales_line') }}
    where invoice_date > current_timestamp

    union all

    select
        'future_date',
        'fact_survey_response',
        response_id::text,
        'start_date ' || coalesce(start_date::text, 'null')
            || '; end_date ' || coalesce(end_date::text, 'null')
            || '; recorded_date ' || coalesce(recorded_date::text, 'null')
            || '; order_date ' || coalesce(order_date::text, 'null')
    from {{ ref('fact_survey_response') }}
    where start_date > current_timestamp
        or end_date > current_timestamp
        or recorded_date > current_timestamp
        or order_date > current_timestamp
),

duplicate_responses as (
    select
        'duplicate_response' as rule_id,
        'fact_survey_response' as source_relation,
        response_id::text as entity_key,
        'response_id appears ' || count(*)::text || ' times' as detail
    from {{ ref('fact_survey_response') }}
    group by response_id
    having count(*) > 1
),

invalid_nps as (
    select
        'invalid_nps' as rule_id,
        'fact_survey_response' as source_relation,
        response_id::text as entity_key,
        'nps ' || coalesce(nps::text, 'null') as detail
    from {{ ref('fact_survey_response') }}
    where nps is null
        or nps < 0
        or nps > 10
        or nps <> trunc(nps)
),

invalid_csat as (
    select
        'invalid_csat' as rule_id,
        'fact_survey_response' as source_relation,
        response_id::text as entity_key,
        'csat ' || coalesce(csat::text, 'null') as detail
    from {{ ref('fact_survey_response') }}
    where csat is null
        or csat < 1
        or csat > 5
        or csat <> trunc(csat)
),

negative_quantities as (
    select
        'negative_quantity' as rule_id,
        'fact_sales_line' as source_relation,
        line_hash::text as entity_key,
        'quantity ' || quantity::text || ' is_cancellation ' || coalesce(is_cancellation::text, 'null') as detail
    from {{ ref('fact_sales_line') }}
    where quantity < 0
        and is_cancellation is not true
),

classified_returns as (
    select
        'classified_return' as rule_id,
        'fact_sales_line' as source_relation,
        line_hash::text as entity_key,
        'quantity ' || quantity::text || ' invoice ' || invoice as detail
    from {{ ref('fact_sales_line') }}
    where quantity < 0
        and is_cancellation is true
),

broken_foreign_keys as (
    select
        'broken_foreign_key' as rule_id,
        'fact_sales_line' as source_relation,
        sales.line_hash::text as entity_key,
        'product_key ' || sales.product_key::text as detail
    from {{ ref('fact_sales_line') }} as sales
    left join {{ ref('dim_product') }} as products
        on products.product_key = sales.product_key
    where products.product_key is null

    union all

    select
        'broken_foreign_key',
        'fact_sales_line',
        sales.line_hash::text,
        'date_key ' || sales.date_key::text
    from {{ ref('fact_sales_line') }} as sales
    left join {{ ref('dim_date') }} as dates
        on dates.date_key = sales.date_key
    where dates.date_key is null

    union all

    select
        'broken_foreign_key',
        'fact_sales_line',
        sales.line_hash::text,
        'customer_key ' || sales.customer_key::text
    from {{ ref('fact_sales_line') }} as sales
    left join {{ ref('dim_customer') }} as customers
        on customers.customer_key = sales.customer_key
    where sales.customer_key is not null
        and customers.customer_key is null

    union all

    select
        'broken_foreign_key',
        'fact_survey_response',
        responses.response_id::text,
        'survey_key ' || responses.survey_key::text
    from {{ ref('fact_survey_response') }} as responses
    left join {{ ref('dim_survey') }} as surveys
        on surveys.survey_key = responses.survey_key
    where surveys.survey_key is null

    union all

    select
        'broken_foreign_key',
        'fact_survey_response',
        responses.response_id::text,
        'touchpoint_key ' || responses.touchpoint_key::text
    from {{ ref('fact_survey_response') }} as responses
    left join {{ ref('dim_touchpoint') }} as touchpoints
        on touchpoints.touchpoint_key = responses.touchpoint_key
    where touchpoints.touchpoint_key is null

    union all

    select
        'broken_foreign_key',
        'fact_survey_response',
        responses.response_id::text,
        'date_key ' || responses.date_key::text
    from {{ ref('fact_survey_response') }} as responses
    left join {{ ref('dim_date') }} as dates
        on dates.date_key = responses.date_key
    where dates.date_key is null

    union all

    select
        'broken_foreign_key',
        'fact_survey_response',
        responses.response_id::text,
        'customer_key ' || responses.customer_key::text
    from {{ ref('fact_survey_response') }} as responses
    left join {{ ref('dim_customer') }} as customers
        on customers.customer_key = responses.customer_key
    where responses.customer_key is not null
        and customers.customer_key is null

    union all

    select
        'broken_foreign_key',
        'fact_comment_theme',
        themes.response_id::text,
        'response_id ' || themes.response_id::text
    from {{ ref('fact_comment_theme') }} as themes
    left join {{ ref('fact_survey_response') }} as responses
        on responses.response_id = themes.response_id
    where responses.response_id is null

    union all

    select
        'broken_foreign_key',
        'fact_comment_theme',
        themes.response_id::text,
        'customer_key ' || themes.customer_key::text
    from {{ ref('fact_comment_theme') }} as themes
    left join {{ ref('dim_customer') }} as customers
        on customers.customer_key = themes.customer_key
    where themes.customer_key is not null
        and customers.customer_key is null

    union all

    select
        'broken_foreign_key',
        'fact_comment_theme',
        themes.response_id::text,
        'theme_key ' || themes.theme_key::text
    from {{ ref('fact_comment_theme') }} as themes
    left join {{ ref('dim_theme') }} as catalog
        on catalog.theme_key = themes.theme_key
    where themes.theme_key is not null
        and catalog.theme_key is null

    union all

    select
        'broken_foreign_key',
        'fact_comment_theme',
        themes.response_id::text,
        'date_key ' || themes.date_key::text
    from {{ ref('fact_comment_theme') }} as themes
    left join {{ ref('dim_date') }} as dates
        on dates.date_key = themes.date_key
    where dates.date_key is null
),

row_count_mismatches as (
    select
        'row_count_mismatch' as rule_id,
        'dq_row_counts' as source_relation,
        entity_name as entity_key,
        'source ' || source_count::text || ' target ' || target_count::text as detail
    from {{ ref('dq_row_counts') }}
    where status = 'fail'
),

stacked as (
    select * from future_dates
    union all
    select * from duplicate_responses
    union all
    select * from invalid_nps
    union all
    select * from invalid_csat
    union all
    select * from negative_quantities
    union all
    select * from classified_returns
    union all
    select * from broken_foreign_keys
    union all
    select * from row_count_mismatches
)

select
    stacked.rule_id,
    rules.rule_name,
    rules.severity,
    stacked.source_relation,
    stacked.entity_key,
    stacked.detail
from stacked
inner join {{ ref('dq_rule') }} as rules
    on rules.rule_id = stacked.rule_id
