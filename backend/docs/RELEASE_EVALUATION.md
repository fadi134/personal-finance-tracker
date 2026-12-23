# Research evaluation record — Phase 8 baseline

Preserve the original reproducible JSON reports and scripts from phases 4–7. The following Windows measurements were reported by the user on 2026-12-23 before Phase 8 changes; these are not new Phase 8 test results.

- Python 3.13.2, Windows 11; 451 passed, 0 failed/skipped, 68 warnings, 26.66 seconds. Earlier combined coverage 85.36% with 5 OCR skips; rerun after enabling OCR.
- pip audit reported 10 entries across five packages, including one duplicated ECDSA advisory. A successful test suite does not imply no vulnerabilities.
- Authenticated API median latency (ms), 5 repetitions, synthetic ledgers:

| Workload | 1,000 | 10,000 |
|---|---:|---:|
| Summary | 3.972 | 11.092 |
| Transactions page | 8.357 | 9.181 |
| Analytics | 28.092 | 260.199 |
| Forecast | 11.569 | 75.388 |
| Digital Twin | 24.934 | 217.921 |
| Simulation | 23.175 | 177.717 |
| NLP | 37.638 | 387.894 |

At 10,000 transactions the NLP p95/max was 429.892 ms; only five measurements, so this is not a robust population tail estimate. Peak Python allocation for NLP was 20,418.8 KiB, not process RAM. No claim about mobile deployment or multi-user concurrency follows from these measurements.

Phase 5: 112-question synthetic NLP challenge accuracy 58.93% -> 84.82%, macro F1 59.48% -> 84.77%; accepted accuracy 98.28% at 51.79% coverage after refinement. Expense ML synthetic challenge accuracy including abstentions 38.33% -> 55.00%; hybrid 42.50% -> 56.67% on 120 descriptions, excluding personalized memory. Exact overlap checking does not eliminate semantic similarity or synthetic-data bias. See `scripts/phase5_evaluation_results.json` and `scripts/evaluate_phase5.py`.

Phase 6: next full-month forecast MAE 3463.89 -> 3037.38 INR versus last-month baseline, RMSE 7582.12 -> 6264.95, WAPE 20.40% -> 17.89%. Nine synthetic history scenarios; irregular/seasonal results remain weak. Eight independent Digital Twin numerical checks passed; mathematical correctness is not evidence of real-world predictive accuracy. See `scripts/phase6_evaluation_results.json` and `scripts/evaluate_phase6.py`.

Reproduction commands: `python -m scripts.evaluate_phase5`, `python -m scripts.evaluate_financial_intents`, `python -m scripts.evaluate_phase6 --output scripts/phase6_evaluation_results.json`, `python -m scripts.benchmark_phase4`, `python -m scripts.benchmark_phase7 --sizes 1000 10000 --repeats 5 --api`. Keep baseline artifacts separate from new runs. Do not publish private statements, ledgers or user-specific models.
