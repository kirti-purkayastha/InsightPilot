-- Historical quarters plus the current year's interim quarters. If the historical file ever
-- contains a quarter that is also in the interim file, the historical (final) row wins.
with hist as (
    select *, false as is_interim from {{ ref('stg_swt__quarterly') }}
),
interim as (
    select i.*, true as is_interim
    from {{ ref('stg_swt__interim') }} as i
    where not exists (
        select 1 from hist as h
        where h.fiscal_year = i.fiscal_year and h.fiscal_quarter = i.fiscal_quarter
    )
)
select * from hist
union all by name
select * from interim
