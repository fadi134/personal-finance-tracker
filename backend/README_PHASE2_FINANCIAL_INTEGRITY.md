# Phase 2 — Financial data integrity

Apply this patch over the latest backend with Phase 1 applied. No schema migration,
new dependencies, frontend changes, or deletion of data is required. Back up your
local database privately before applying any backend update.

## Changes

- CSV monetary fields now accept explicit supported numeric formats (including
  rupee/INR/Rs prefixes, Indian and Western digit grouping, signs, parentheses,
  and existing Dr/Cr suffixes). Invalid strings are rejected rather than stripped
  into unrelated numbers. Amounts must be positive, finite, in the range supported
  by Numeric(12,2), and exactly representable to two decimal places. Balances use
  Numeric(14,2), may be negative or zero, and must also be exact. A blank or dash
  balance remains optional. An invalid nonblank balance is now a row error, not
  an ignored balance. Existing skip_invalid CSV behavior still applies.
- The shared PDF/CSV persistence service validates every row before deduplication
  or writes. Invalid PDF money is rejected with HTTP 422 before any OCR preview
  or save. This is not an audit of every bank parser's text extraction accuracy.
- Unreferenced duplicate matching uses the same capped display text as storage;
  raw narration distinguishes long descriptions with the same 255-character
  prefix. Existing raw narration must be present and agree for long-text matches.
- Allocate existing rows once each; known balances get priority over missing
  balances, and already matched references cannot suppress another row. Missing
  balances are still wildcards. A file with repeated purchases preserves their
  multiplicity, and reference lookups are batched. Matching uses a single
  date-scoped read for unreferenced rows, restricted to the authenticated user.
- Regression tests reconcile dashboard, analytics, forecasting, twin and assistant
  calculations, including refunds, reimbursements, transfer exclusion and cents.
  Existing accounting semantics are intentionally unchanged: Refunds are income;
  shared expense repayments reduce spending and are not earnings. No transfer
  inference, historical deduplication or balance reconstruction is introduced.

## Run

From the backend virtual environment:

    python -m pip check
    python -m pytest -q tests/test_financial_integrity.py -rs
    python -m pytest -q -rs

Isolated test run: 400 passed, 7 skipped in 18.77s. The skips depend on python-jose,
which is not installed in the test environment. No user database was used.

## Remaining limits

Sequential reimport is tested, not concurrent import serialization. The existing
manual matching heuristic (amount/direction/date) remains unchanged and can still
be ambiguous. Old rows without full raw text, cross-source differing descriptions,
and unrecognized bank references cannot reliably be matched. Large ledger SQL
aggregation precision and database concurrency need further benchmarking and
review. The patch does not rewrite prior financial records or repair historical
rounding or duplicates. Security hardening, including OCR token authentication,
remains Phase 3.
