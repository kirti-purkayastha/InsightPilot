# Model card: forecasting & anomaly detection

## Intended use

Short-horizon (6-month) statistical baselines for monitoring dashboards and the weekly brief:
"is the latest month unusual, and where is the series heading if recent patterns continue?"
**Not intended** for clinical, regulatory or investment decisions. Adverse-reaction counts model
*reporting volume*, not drug safety.

## Method

| Step | Detail |
|---|---|
| Models | `statsforecast` AutoETS, AutoARIMA (and Naive random walk for macro targets) |
| Baseline | **SeasonalNaive** (season length 12) is always backtested alongside |
| Backtest | Rolling origin: 6 windows × 6-month horizon, step 1 month (36 out-of-sample predictions per model) |
| Metrics | MAE, RMSE, MASE (MAE ÷ in-sample seasonal-naive MAE on data before the first cutoff), skill vs baseline = 1 − MAE/MAE_baseline |
| Selection | Lowest backtest MAE. **The baseline is selected if it wins**; ties go to the simpler model |
| Forecast | Selected model refit on the full history; 80% and 95% prediction intervals |
| Anomalies (monthly) | Robust STL (period 12, seasonal smoother 13). Score = residual ÷ noise scale, where noise scale = max(MAD of residuals, MAD of seasonal differences ÷ √2, 1% of level) × 1.4826. Leading zeros and a two-season burn-in are skipped |
| Anomalies (daily FX) | Robust z-score of each log return against the trailing 250 business days |

## Results (live data, run 2026-12-06)

Canada Vigilance extract dated 2024-11-30 (monthly series from 2014-01). Bank of Canada data to
2026-12-04 (monthly series from 2010-01).

| Domain | Target | Selected | MAE | MASE | Baseline MAE | Skill vs baseline |
|---|---|---|---:|---:|---:|---:|
| drug_shortages | Total reports / month | AutoARIMA | 741 | 0.92 | 1,482 | **+50%** |
| drug_shortages | Serious reports / month | AutoARIMA | 744 | 1.22 | 1,427 | **+48%** |
| drug_shortages | "General disorders…" SOC reports / month | AutoARIMA | 394 | 0.75 | 702 | **+44%** |
| canada_macro | Total CPI, % y/y | AutoARIMA | 0.30 pp | 0.22 | 0.94 pp | **+68%** |
| canada_macro | CPI-trim, % y/y | AutoARIMA | 0.22 pp | 0.33 | 0.97 pp | **+77%** |
| canada_macro | USD/CAD monthly avg | **Naive** | 0.0206 | 0.45 | 0.0304 | +32% |

Full per-model tables: `ml_backtest_metrics` in each domain's app tables, or the Forecasts page.

### Reading these honestly

* **Seasonal-naive is a weak baseline for these series.** It beats nothing here, but that says
  more about the baseline than about the models: none of these series is strongly seasonal. The
  more telling comparison is against the plain **Naive** (last value) model, which was added for
  macro targets:
  * USD/CAD: AutoETS and AutoARIMA collapse to a random walk, with MAE identical to Naive's.
    The selection rule therefore picks Naive. **No model beats a random walk on FX**, which is
    what theory predicts.
  * Total CPI y/y: AutoETS ties Naive (0.536). Only AutoARIMA adds value (0.299).
* **MASE above 1 on drug-report targets.** The backtest windows cover 2024, when report volume
  jumped (Oct–Nov 2024: 10.4k and 12.3k against ~7–8k earlier). Errors in that period exceed the
  in-sample seasonal-naive scale. The anomaly detector flags exactly this surge (Nov 2024:
  12,321 against ~8,700 expected).
* **Interval caveat:** intervals assume the residual behaviour of the training period. Reporting
  surges (batch MAH submissions) break that assumption.

## Anomalies found (examples from live data)

* `total_reports` Nov 2024: 12,321 against ~8,729 expected (score 8.6).
* `ingredient_spikes` infliximab Nov 2024: 2,678 against ~1,175 expected; vedolizumab Oct–Nov
  2024. These coincide with the overall surge, consistent with batch reporting by manufacturers.
* risankizumab Dec 2022–Feb 2023: 0–1 reports a month between months of 70–110. That is a
  reporting gap, not a safety signal.
* USD/CAD 2025-02-04 (−1.78%) and 2025-04-03 (−1.77%): FX shock days.

## Limitations

1. Univariate models: no covariates (policy announcements, product launches, label changes).
2. Report counts depend on reporting behaviour; spikes are often administrative.
3. The Canada Vigilance extract lags upstream by months; forecasts start from the extract date,
   not today.
4. Six 6-month windows is a small backtest. Treat metric differences under ~10% as noise.
5. Ingredient synonyms are merged by identical product sets (see decisions D6). Blinded-study
   products that list many candidate ingredients still attribute a report to each of them.
