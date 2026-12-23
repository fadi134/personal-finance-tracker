# Phase 6 — Predictive model evaluation and Digital Twin validation

## Install

Overlay this patch on the backend after Phases 1–5. No existing runtime files
are replaced; no API changes, new dependencies, database migrations or feature
additions. Run from the backend directory in the activated development environment:

```cmd
python -m pytest -q tests/test_phase6_predictive_validation.py tests/test_expense_prediction.py tests/test_digital_twin.py -rs
python -m scripts.evaluate_phase6 --output scripts/phase6_evaluation_results.json
python -m pytest -q -rs
```

The evaluation creates an in-memory SQLite ledger, seeded with entirely synthetic
transactions for nine separate fictional users. It never opens `finance.db`,
loads real statements, or sends data outside the machine. The optional output
path is overwritten with the synthetic report. Run normal Python, not `python -O`,
because the evaluation uses assertions for numerical checks.

## Experimental protocol

- Nine deterministic scenarios: stable, rising, falling, seasonal, one-off
  shocks, irregular signed net spending, missing months, observed zero net
  spending and short history. Eight have 24 calendar months, one has three.
- At each historical origin (first day of a month), invoke the actual deployed
  forecasting service against the synthetic ledger. Its training window is
  limited to earlier calendar months, excluding the first observed month and
  requiring at least three consecutive usable months. The production model
  selects from the same three existing methods and retains its separate
  two-month holdout where enough history is present.
- Compare to fixed last-month, three-month simple-average and three-month
  weighted-average estimates using the identical past window and scored
  origin-target pairs. Do not choose or tune a new model on these results.
- Horizon 1 measures the current-month baseline, one step after the most recent
  complete calendar month. It is **not** a future-month API forecast. Horizon 2
  is the first future full month returned by the endpoint, horizons 3 and 4
  are its second and third future full months. Each is scored separately.
- Missing targets are not zero; skip them. Observed zero net spending (a fully
  reimbursed expense) is a legitimate target. Insufficient-history origins
  and targets beyond fixture coverage are counted separately. Later targets
  may still be scored even if an intervening target is missing.
- Truth is defined by the synthetic fixtures independently of the forecast
  aggregation. Tests perturb later transactions to check that earlier forecasts
  are unchanged, including with a different user's data in the same database.
- The pooled metrics combine all eligible origin-target pairs per horizon.
  Overlapping targets and scenarios are not independent real-world observations.

MAE = mean absolute error in INR. RMSE = root mean squared error in INR.
WAPE = 100 times sum of absolute errors divided by sum of absolute actuals;
absolute actuals handle negative net spending. WAPE is null if the denominator
is zero. Mean signed error = mean(predicted minus actual), in INR. All metrics
are rounded to two decimal places for reporting. No accuracy percentage is
inferred by subtracting WAPE from 100.

## Recorded results

From `scripts/phase6_evaluation_results.json`:

| Horizon | Pairs | Deployed MAE | Last-month MAE | Deployed RMSE | Last-month RMSE | Deployed WAPE | Last-month WAPE |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 152 | 2626.64 | 3381.58 | 6031.18 | 8097.76 | 15.49% | 19.95% |
| 2 | 144 | 3037.38 | 3463.89 | 6264.95 | 7582.12 | 17.89% | 20.40% |
| 3 | 137 | 2908.64 | 2922.63 | 5329.96 | 6182.63 | 17.32% | 17.40% |
| 4 | 129 | 3097.29 | 3804.65 | 5476.95 | 7955.75 | 18.57% | 22.81% |

The deployed method has lower pooled MAE than the last-month baseline at all
four horizons, but it does not have the lowest RMSE against every fixed-average
comparator. The first future full-month forecast has MAE 3037.38 INR vs 3463.89
INR for the last-month baseline. It has much higher errors on seasonal,
shock-driven and signed irregular spending than on stable spending. The stable
case has zero error by construction; it is a sanity check, not evidence of
perfect generalization. The JSON includes each scored pair, model selections,
per-scenario and pooled metrics for all comparators, skipped counts and eight
Digital Twin checks. No production model or threshold was changed based on
these synthetic experiments.

## Digital Twin validation

The evaluation checks baseline state and cash-flow reconciliation, no-change
simulation, category reduction, reduced income, combined changes, shortfall,
savings-goal timing and read-only behavior. Added regression tests also check
negative net spending, cent-level rounding, year boundaries, goal boundary
conditions, edits/deletes, insufficient history, missing targets, comparator
alignment and no future-data leakage. These checks validate the arithmetic
under specified assumptions, not future financial behavior or account balances.

## Verification environment

Reconstructed the latest uploaded `backend (3).zip` with the five previous
patches in order and the three Phase 1 obsolete-file deletions. Private database
and environment files were not extracted. On the available Linux environment:

- New validation plus existing forecast and twin tests: 44 passed, 1 skipped.
- Full suite: 436 passed, 11 skipped, 1 failed. The failure was the existing
  Phase 4 import-route test because `python-jose` was missing; skips were due to
  missing `python-jose` or `bcrypt`. Attempted installation did not find a
  package distribution in the environment. No application assertion failed in
  the tests that could execute. Full Windows regression verification is pending.
- All eight synthetic Digital Twin checks passed.

The report is reproducible, but synthetic scenarios are not independently
collected user data. The app has no verified statement completeness or account
balance data. The current forecasting model is a recent-level model without
explicit seasonality, trend extrapolation or calibrated uncertainty intervals.
Real accuracy requires a separately collected, anonymized and consented
historical dataset with known monthly coverage; model selection must not be
tuned on the final test data. No empirical real-user forecast-accuracy claim
is supported by this phase.
