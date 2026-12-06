# Interview notes: 12 questions I expect

**1. Why these datasets?**
Canada Vigilance is the data I'd touch in a Canadian biopharma safety role, and it is messy in
realistic ways:
- `$`-delimited files with unescaped quotes and records broken across lines;
- two-digit years;
- duplicate and linked reports;
- one ingredient spelled seven ways.

The Bank of Canada data is the opposite: clean, an API, daily. The BC surgical wait times are
health-system data:
- suppressed small cells;
- a provincial row mixed in with the health authorities;
- a gap between the quarterly and annual releases;
- a population denominator from another publisher.

Three very different domains running through one engine is the evidence that the engine is
generic.

**2. How do you stop the LLM from running something dangerous?**
There are two independent layers.
1. A sqlglot AST gate requires:
   - exactly one statement, and it must be a query;
   - every table on the domain allow-list (CTE names excepted, no catalog or schema prefixes);
   - no file, network, settings or catalog functions (`read_csv`, `glob`, `getenv`,
     `duckdb_*`…).

   The query is then wrapped in a `LIMIT row_limit+1`.
2. The database itself is opened `read_only`, with `enable_external_access=false` and the
   configuration locked. A timer interrupts any query past the timeout.

28 parametrised cases plus a CTE-shadowing test cover DROP, multi-statement, ATTACH, COPY, PRAGMA, `SELECT INTO`,
information_schema, file paths as tables and more.

**3. How do you know the text-to-SQL works?**
I built an execution-accuracy harness:
- 84 golden questions across three domains, each with hand-written SQL checked against the
  real data;
- scoring by result-set equivalence (names, column order and extra columns ignored; row order
  only where it matters);
- an oracle replay of the gold SQL, which must score 100%, so the scorer itself is tested.

A model run that never saw the gold SQL or the database scored 81/84. I published the three
misses:
- on macro, the model read "largest score" as largest |score|;
- on BC, it twice returned the right quarter as "2023/24 Q1" where the gold SQL returns the
  date.

I kept the BC misses as failures rather than editing the gold SQL after seeing the answers.

**4. Isn't 96–100% suspiciously high?**
It measures the pipeline at its best. The questions are explicit and the prompt carries
dbt-documented schemas with real category values. It's a regression baseline, not a claim about
messy user questions. Free-tier models haven't been measured yet, and I expect them to score
lower. The harness makes that comparison one command.

**5. Why is the baseline sometimes the "winner"?**
Every target is backtested on rolling origins against seasonal-naive, and ties go to the simpler
model. For USD/CAD, ETS, ARIMA and Naive tie, because exchange rates are close to a random walk.
Shipping "AutoARIMA" there would be dressing up a random walk. The app and the brief say the
baseline won.

**6. How did you handle anomaly false positives?**
The first version flagged 334 points. Low-count ingredient series made the residual MAD tiny, so
everything looked extreme. I set the noise scale to the max of:
- the residual MAD;
- the seasonal-difference MAD ÷ √2;
- 1% of the series level.

I also dropped leading zeros (pre-launch periods) and added a two-season burn-in. That brought
it to 71 flags that match visible events. One remaining flag, risankizumab's reporting gap, is
real and documented.

**7. Why DuckDB and Parquet instead of Postgres or Snowflake?**
- Zero cost and zero ops.
- The warehouse is a file: dbt-duckdb gives real dbt with tests and docs.
- The app reads a few MB of Parquet per domain, so it runs on a laptop or a small container.

The modelling is portable: the SQL is dbt, and the same layers would run on Snowflake with a
profile change.

**8. How does RAG avoid hallucinating?**
The prompt allows only the numbered sources, and every claim must cite [n]. Answers keep only
the citations they actually use. With no LLM, the feature returns the passages themselves
(extractive).

Retrieval is measured too: hit@4 is 100% on all three domains, and hit@1 is 60% on macro. The
near-duplicate rate announcements differ mostly by date, so I added a lexical re-rank that keeps
numbers. Date-aware filtering is on the roadmap.

**9. What would you change for production?**
- Run the LLM step behind a service with per-user quotas.
- Use conformal intervals.
- Monitor data freshness and drift (alert when an extract is late).
- Put the eval in CI against a pinned model.
- Store artifacts in object storage instead of git.
- Add authentication.

Most of these are swaps behind existing interfaces: `LLMClient`, `DomainService`,
`materialise_app_db`.

**10. What are you proudest of / what was hardest?**
The hardest part was the Canada Vigilance ingest:
- a custom streaming parser for broken records;
- a year-pivot fix that moved 1960s dates out of the 2060s;
- an ingredient canonicalisation that removed up to 7× double counting.

I'm proudest of the honesty mechanisms:
- the baseline can win;
- reports ≠ incidence is stated wherever the counts appear;
- the no-key mode;
- an eval harness that tests its own scorer.

**11. How do you decide whether a change in wait times is real?**
With a control chart rather than a month-on-month comparison. Each series gets an XmR chart:
- limits are computed from a stated baseline (for BC, the three fiscal years after the
  pandemic recovery);
- new points are judged against it with the standard special-cause rules (outside limits,
  shift of 8, trend of 6, 2 of 3 beyond 2σ, hugging).

Every signal is explained in words, says whether it is favourable, and names the rule. The
limits never adapt to the point being judged, which is the common mistake. I used XmR rather
than u-charts because the denominators per point are not available and overdispersion would
make u-chart limits too tight.

**12. Interior's surgery rate is 32% above the rest of BC. Is that significant, and so what?**
It is significant: an exact conditional test with Holm correction gives p ≈ 0. But at these
volumes almost everything is significant, so I lead with the size and the caveats, not the
p-value:
- these are crude rates by *place of service*;
- they are not age-standardised, and health authorities' age profiles differ;
- PHSA's provincial services are excluded.

The test earns its keep on small subsets (a single procedure, an age group), where the
intervals are wide and eyeballing misleads. The next step would be age-standardised rates by
place of residence, which needs data the open release doesn't include.
