# Backend v1.0.0 — release candidate / Phase 8

This patch freezes feature scope. It uses backend (3).zip with phases 1–7 applied, not your live Windows working tree. Existing API contracts, database schema, shared/personal model files, secret and user passwords are unchanged. The FastAPI application already declares version 1.0.0. Do not tag the release as verified until the checks below pass.

## Upgrade an existing installation (Windows CMD)

1. Stop the frontend/backend. Back up `finance.db`, `.env`, any SQLite sidecars (if present), and `category_models/user_*.json` privately; keep a Git checkpoint of source code. Do not share them. Extract this patch at the backend root; merge any local edits. The patch cannot delete files: after checking any custom consumers, delete `app\services\import_service.py` and `app\services\pdf_import_service.py`. Both were superseded by `statement_import_service.py`; `merchant_service.py` is retained for `scripts.merchant_lookup`. No migration is required on an already current database.
2. Prefer a clean virtual environment to eliminate obsolete dependencies and isolate release validation. From backend, using your installed Python 3.13:

```cmd
python -m pip freeze > requirements-before-phase8.txt
deactivate
py -3.13 -m venv .venv-release
.venv-release\Scripts\activate
python -m pip install -r requirements-dev.txt
python -m pip check
```

If you reuse your existing environment instead, install `requirements-dev.txt` first, then `python -m pip uninstall -y python-jose ecdsa`. Remove `pyasn1` and `rsa` only if no remaining software requires them; check `python -m pip show pyasn1 rsa` (Required-by). If pyasn1 is required, upgrade to `pyasn1>=0.6.5` per your audit. Run `python -m pip check` again. A clean environment is safer than pruning a shared one. Do not install a package named `jwt`; use `PyJWT`.

The dnspython minimum (2.9.2) is based on the supplied audit; if your package index cannot resolve it, stop and investigate rather than bypassing it. PyJWT minimum 2.13 was exercised in the isolated test environment. No Windows dependency lock is asserted in advance.

3. Configure installed Tesseract (English language data required):

```cmd
set "TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe"
set "PATH=C:\Program Files\Tesseract-OCR;%PATH%"
tesseract --version
```

4. Run `python -m pytest -q tests/test_phase8_finalization.py tests/test_security_hardening.py -rs`, then `python -m scripts.check_phase7 --min-coverage 85`. Expect no failures or skips. Existing API authentication tokens using HS256 with a valid string subject and integer expiration remain compatible if the secret is unchanged. Existing bcrypt hashes are unchanged. If necessary log in again.
5. Run `python -m pip install pip-audit` in the release test environment, then `python -m pip_audit`. This uses vulnerability databases over the internet but does not need financial records. Do not use `--ignore-vuln` to claim a clean audit. If Pillow still has no fix, record the advisory, affected versions, code-path review, residual exposure, and whether to defer distribution. OCR uses `PIL.Image.fromarray`, not `ImageMath` directly; that does not establish that all transitive code paths are safe. The patch does not downgrade Pillow blindly.
6. Review warnings with `python -m pytest -q -ra -W default`. LogisticRegression compatibility selects `alpha=1/C` when the constructor supports alpha, otherwise C. This retains the intended regularization without globally filtering warnings. AnyIO/Pytest and Starlette/HTTPX compatibility warnings require verifying a compatible dependency set on Windows; this patch does not force an untested TestClient transport switch. Check `python -m pip show anyio pytest starlette fastapi httpx` if they persist.
7. After successful tests, capture the exact environment (`python -m pip freeze > requirements-release-windows.lock.txt`). Prefer freezing before adding optional audit tooling, or capture separate test and packaging locks. Verify the lock in a second clean Python 3.13 Windows venv (`python -m pip install -r requirements-release-windows.lock.txt` then run quality gate). It is platform-specific, not a hash-locked supply-chain guarantee. Keep audit outputs and benchmark reports local if they contain machine paths. Use `python -m scripts.benchmark_phase7 --sizes 1000 10000 --repeats 5 --api --output reports/phase7/benchmark.json` to compare with the previous results.

## Fresh installation only

Install the dependencies as above. Copy `.env.example` to `.env` (only if absent), generate a secret using `python -c "import secrets; print(secrets.token_hex(32))"`, set `SECRET_KEY` to that value privately. Run `python -m scripts.init_database` only when finance.db does not exist. The historical first Alembic revision assumes earlier tables already exist, so running `alembic upgrade head` against an empty database is not a complete bootstrap. The new initializer creates current ORM tables and stamps the existing migration head, refusing to touch an existing file. If initialization fails, inspect the newly created file and retry only after removing that failed fresh file yourself. For an existing database, inspect `alembic current` and use the historical migration chain only after verifying schema and making a backup. Never stamp an unknown existing database merely to hide schema errors.

Optional: `python -m scripts.load_merchants` populates the legacy dictionary table from the bundled CSV for manual diagnostics. The active categorization service reads the dictionary file. Preserve the shared `category_models/starter.json`. Start the backend with `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. Open `/docs` or `/openapi.json` on that local server; frontend development uses the configured localhost:5173 origin. This guide is for source-based local setup, not a complete frozen executable installer. A packaged application must use a writable user data directory rather than assuming its source directory is writable.

## Release criteria

- Fresh Windows environment reproducible and pip check clean.
- Regression gate at >=85% combined statement/branch coverage, zero failed/skipped tests; warnings reviewed.
- Dependency audit rerun; findings resolved or explicitly documented and accepted before distribution.
- Smoke-test registration, login, existing data, import, review, dashboard, budgets, forecast, twin, NLP, and sign-out using test accounts.
- Existing database preserved and private files excluded from Git. `.gitignore` does not untrack already committed data.
- Commit source changes, review diff, and tag `v1.0.0` only after the above gates. No new financial features.

See `docs/BACKEND_V1.md` and `docs/RELEASE_EVALUATION.md` for API, architecture, and research results.
