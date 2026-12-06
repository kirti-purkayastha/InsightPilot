-- Reports minus those flagged in report_links as duplicates of another report.
with duplicates as (
    select distinct report_id
    from {{ ref('stg_cv__report_links') }}
    where link_type = 'Duplicate'
)

select r.*
from {{ ref('stg_cv__reports') }} as r
anti join duplicates as d on r.report_id = d.report_id
