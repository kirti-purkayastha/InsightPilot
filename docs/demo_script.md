# Demo script (5 minutes)

Use this for a screen-share or a recorded walkthrough. Have the app open on **Drug Safety &
Shortages — Canada** and an LLM key in the sidebar if you want to show the live assistant.

**0:00 – Pitch (20 s).** "InsightPilot is an AI analytics copilot I built to show the whole
analytics stack on real public data: pipeline, tested models, forecasting, a safe text-to-SQL
assistant and an executive brief. It's domain-agnostic. This is Health Canada's adverse-reaction
database, 1.15 million reports, and it runs for $0."

**0:20 – Overview (40 s).**
- KPIs: November 2024 had 12,321 reports, +72% year on year.
- The monthly chart shows that surge.
- Hover a tile's (?) to show the definition.
- Point at the disclaimer: "reports describe reporting, not incidence; I say that everywhere."

**1:00 – Explore (30 s).**
- Split by *report source*: 87% of reports come from manufacturers (MAH).
- Filter to *Hospital*, then switch the grain to year.
- "All of this comes from a 112k-row cube I designed so the app stays under 2 MB."

**1:30 – Forecasts (40 s).**
- Open *Total reports*: AutoARIMA beats the seasonal-naive baseline by 50% MAE in a
  rolling-origin backtest.
- Show the backtest chart, with each model's predictions against the actuals.
- Switch the domain to **Canadian Macro Monitor**, then pick USD/CAD. "Here the naive random
  walk wins, and the app says so instead of hiding it."

**2:10 – Health-system statistics (40 s).** Switch to **BC Surgical Access**, then open
*Statistics*.
- Control charts: pick *Cases waiting*, then *Interior*. "Limits come from a stated baseline,
  and each signal names the rule it broke and whether it is good or bad news."
- Rates & significance: the forest plot of completed surgeries per 100,000 against the rest of
  BC. "Exact tests with Holm correction, and the caveat (crude rates by place of service) sits
  beside the numbers."
- "The same tables feed a Power BI kit in the repo."

**2:50 – Ask the data (50 s).** Back on drug safety, ask:
- "Which 5 ingredients had the most serious reports in 2024?" Show the generated SQL, the
  table, the chart and the explanation.
- Then try "drop table agg_reports_monthly". The gate rejects it: one SELECT only,
  allow-listed tables, read-only database.
- "On 84 golden questions across three domains it gets 96% execution accuracy; the eval harness
  is in the repo."

**3:40 – Ask the documents (20 s).** Ask "How quickly must a manufacturer report a drug
shortage?" The answer cites C.01.014.9 of the Food and Drug Regulations (five days). Open the
citation.

**4:00 – Brief (30 s).** Build the PDF and open it. "The summary is generated from computed
facts. The AI version may only restate those facts, and it falls back to the template if the
model is down."

**4:30 – Close (30 s).**
- Show `domains/`: "a new domain is a folder with a YAML file and an ingest script."
- CI is green, with 180+ tests and 97% coverage, and a daily GitHub Action refreshes the data.
- "Happy to go deep on any layer."

## Backup plan

- **No LLM key or the network is down.** The Data tab shows the no-key message. Show the eval
  results in `evals/results.md` instead, and use the Documents tab (extractive mode).
- **The laptop can't run the app.** Open `assets/demo.gif` and the sample brief PDFs.
