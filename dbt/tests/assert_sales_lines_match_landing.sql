select line_hash from {{ ref('fact_sales_line') }}
except
select line_hash from {{ ref('stg_transaction_line') }}

union all

select line_hash from {{ ref('stg_transaction_line') }}
except
select line_hash from {{ ref('fact_sales_line') }}
