-- One row per (report, MedDRA preferred term) for de-duplicated reports.
select distinct
    x.report_id,
    x.preferred_term,
    x.system_organ_class
from {{ ref('stg_cv__reactions') }} as x
inner join {{ ref('int_cv__reports_deduplicated') }} as r
    on x.report_id = r.report_id
where x.preferred_term is not null
