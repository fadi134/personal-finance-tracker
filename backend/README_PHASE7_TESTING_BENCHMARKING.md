# Phase 7 — Testing and benchmarking

Additive testing/benchmarking patch for the Phase 6 backend. No production service, API, schema, or model changes. Merge the .gitignore addition with local rules. No requirements changes. Run from backend in its activated virtual environment. Back up private data separately; never share .env, ledgers, statements or unsanitized logs.

## Local verification

```cmd
python -m pip install -r requirements-dev.txt
python -m pip check
python -m pytest -q tests/test_phase7_system.py -rs
python -m scripts.check_phase7
```

The gate checks required modules and dependency compatibility, runs pytest with statement/branch coverage, saves JUnit and coverage JSON in `reports/phase7/`, and fails if tests fail or skip. For an exploratory run only, `--allow-skips` permits skips but not failed tests. For the 85% combined coverage target, run `python -m scripts.check_phase7 --min-coverage 85`. The default reports coverage without imposing a threshold. If the gate fails, inspect the failure; do not hide skips. The existing test suite includes local PDF fixtures, which must stay private. Install Tesseract as before and set TESSERACT_CMD if needed.

Warnings: use `python -m pytest -q -ra -W default` to inspect warnings; `python -m pytest -q -W error::DeprecationWarning` is an optional diagnostic. Fix project-owned warnings at their source rather than globally filtering warnings. The available environment did not reproduce the user's earlier Windows warning summary; exact Windows warnings remain unverified.

## Benchmark

```cmd
python -m scripts.benchmark_phase7 --sizes 1000 10000 50000 --repeats 20 --api --output reports/phase7/benchmark.json
```

Remove `--api` for service-only benchmarking. For a quick smoke run use `--sizes 1000 --repeats 5`. Each case builds a temporary file-backed SQLite database with six months of synthetic records for user 1 and 10% additional rows for user 2. It verifies that the summary contains only the first user's records, that forecast/simulation/NLP have sufficient data, that repeat outputs are stable, and that no read workload changes the summary. The API option uses actual JWT authentication and only overrides the database dependency; default database connection checkout is blocked. It exercises in-process TestClient, not network round trips. The normal app may read local environment configuration on import, but an explicit synthetic key takes precedence and no real ledger is queried. No personal credentials or financial records are needed. Memory is one separate tracemalloc sample (Python allocations, not process RAM); p95 is nearest rank (with five samples it is simply the maximum). JSON byte count is reserialized output size, not HTTP wire size. Service timings include DB/session work, not response serialization. No concurrency or cold start claims. Run at least 20 repetitions for more useful local p95 estimates.

## Measured findings

`phase7_benchmark_results.json` contains actual service timings on Linux, five repetitions per case, no API mode. At 50,000 user transactions (55,000 total), advanced analytics and NLP showed approximately 101 MiB peak Python allocation; NLP median ~2 seconds. These are hotspots, not proof of a production latency target. Consider narrower analytics queries or avoiding unnecessary repeated calculations in a later bugfix/refinement only if your real workload justifies it. No production optimization was made in this phase.

`phase7_validation_results.json` records baseline coverage and test counts. Baseline: 436 passed, 1 failed, 11 skipped; the failure and skips are caused by absent python-jose/bcrypt. Combined statement and branch coverage ~77.79%, below the 85% target, with API modules especially under-tested because auth dependencies were missing. New targeted tests: two passed and one authenticated API workflow skipped. A post-patch coverage file was produced (~77.81%) but the run did not complete its terminal summary within the execution budget. Do not claim a fully passing suite until Windows verification. The existing phase 4 import-route test is deliberately not skipped to conceal the missing dependency.

## Dependency security review (optional network step)

Use the activated backend venv, not a system-wide environment. `pip check` checks compatibility, not vulnerabilities. Install the optional audit tool and scan the installed packages:

```cmd
python -m pip install pip-audit
python -m pip_audit --local --format json --output reports/phase7/dependency-audit.json
```

Create the reports directory first by running the gate or benchmark. This step requires internet for package/advisory lookups and may send package names and versions, not financial data. Review results and resolve confirmed findings before release; rerun tests after changes. No live vulnerability scan was completed here (tool unavailable). No dependency upgrades were made without a verified need.

## Release gate

Complete local full suite with zero unexplained skips/failures, inspect warnings, document coverage shortfalls, run the authenticated API benchmark, review dependency audit, and record measured local performance before marking Phase 7 verified. No new user-facing features or database migrations.
