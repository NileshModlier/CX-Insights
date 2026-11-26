select
    load_id,
    source_name::text as source_name,
    file_name::text as file_name,
    file_checksum::text as file_checksum,
    status::text as status,
    rows_read::integer as rows_read,
    rows_inserted::integer as rows_inserted,
    rows_skipped::integer as rows_skipped,
    watermark_value::timestamp as watermark_value,
    started_at::timestamptz as started_at,
    finished_at::timestamptz as finished_at,
    message::text as message
from {{ source('ops', 'load_log') }}
