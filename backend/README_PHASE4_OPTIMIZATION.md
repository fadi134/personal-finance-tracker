# Phase 4 — Database and API optimization

Apply after Phases 1–3. Stop the backend, back up your database privately and extract this archive into the backend directory, replacing the files included. No dependencies, file deletions, environment changes, schema migrations, or new endpoints are required. Existing success response fields and financial policies are unchanged. A busy SQLite database may now produce HTTP 503 with Retry-After: 1 on CSV/PDF imports instead of an unexpected error; retry after the competing writer has finished.

## Changes

- Dashboard summary combines five monetary aggregates and transaction count in one SQL statement (previously six). Monthly expenses combines expense and reimbursement sums in one statement (previously two). NULL categories, transfers, shared repayments, and months containing only income are handled as before. Both queries use the existing Decimal conversion/accounting helpers; this is not a redesign of SQLite's underlying NUMERIC storage.
- The Digital Twin queries only the current summary/recurrence fields and historical monthly timeline it uses, rather than constructing two full analytics responses. The forecast model, current recurrence evidence, simulation rules and public response structure are unchanged. Three SELECTs remain when sufficient history exists. No cached user financial state.
- Import resolves duplicates first and skips the merchant dictionary, ML model initialization and manual-transaction search when every incoming row is a duplicate. Otherwise manual matching uses an indexed queue keyed by direction, exact amount and day. Each candidate can be consumed once; the nearest date then lowest ID wins, as previously. This preserves the existing heuristic, not a guarantee that every ambiguous same-amount payment is matched correctly.
- The shared active PDF/CSV import service reserves the SQLite writer before reading references, duplicate counts and manual candidates. It retains the lock through commit or rollback; across separate SQLite connections to the same file the second import sees the first committed import, or fails safely if the lock cannot be acquired. An existing physical transaction uses a zero-row update to reserve the writer, never commits work early. Validation is done before locking. Parsing/OCR remains outside the lock. SQLite BUSY/LOCKED errors become a retryable import error after rollback; other failures propagate through the existing sanitized handler. No process-local mutex, WAL switch, timeout increase or extra unique constraint on unreferenced purchases.
- The synthetic query plan uses ix_txn_user_date and the unique user_id/external_ref autoindex. No redundant indexes added. The existing local database's indexes/migration state were not checked; verify separately before changing production schema.

## Tests

From the backend virtual environment:

```cmd
python -m pip check
python -m pytest -q tests/test_phase4_optimization.py -rs
python -m pytest -q -rs
```

Observed in the isolated reconstructed Phase 3 + Phase 4 source with actual JWT/bcrypt dependencies: 10 targeted tests passed, 427 total passed, zero skipped, 23.23 s for the complete suite. Includes separate file-backed SQLite connections importing the same statement concurrently, reference and no-reference cases, lock contention/rollback/retry, failure atomicity, dashboard query counts, matching order and twin analytics equivalence. API contention status tested by invoking the route with a simulated busy service error. No Windows runtime or live financial database was tested.

## Reproduce synthetic benchmarks

```cmd
python -m scripts.benchmark_phase4
```

The script creates a temporary synthetic SQLite database (12,300 ledger rows across two users, 6,210 synthetic merchants), uses a temporary model directory with only the optional starter model, and deletes temporary data on exit. It does not open the real finance.db. Five warm timings are summarized by median; tracemalloc peak Python allocations measured in separate calls. The manual matching benchmark is an isolated algorithm test with 4,000 candidates and 1,000 incoming rows, not whole-file import. Duplicate reimport uses 300 referenced rows. The same script was run against Phase 3 and Phase 4. Raw measurements and result SHA-256 hashes are in scripts/phase4_benchmark_results.json; outputs matched for all five workloads. Timings are service-level, not end-to-end HTTP/OCR or native memory measurements; hardware, data distribution and model availability affect results.

## Limitations and tradeoffs

SQLite has a single writer, so even different users' imports may wait while categorization and commits finish. A timed-out import must be retried, not assumed saved. This protects imports through the shared service on the same database file; it is not a distributed lock for non-SQLite databases, not a guarantee against direct DB writes or all concurrent manual-edit races. No broad rewrite of old unused import services. Dashboard and manual matching trade a small increase in Python allocations for reduced work. No new indexes, database migrations, changes to storage precision, or persistent cache. Large-ledger accuracy beyond tested cases, network latency, OCR profiling and other query paths remain follow-up work.
