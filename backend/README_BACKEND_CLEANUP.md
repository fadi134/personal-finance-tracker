# Phase 1 — Backend cleanup and dependency standardization

Base: the uploaded `backend (3).zip`. This is an overlay patch, not a complete backend.
No schema migration, API change, new application feature, or user-data change is included.

## Apply on Windows (CMD)

1. From the repository, commit/back up the current source changes you want to retain.
   Keep private databases, credentials and statements outside any public commit.
2. Extract the ZIP contents into `finance/backend/` (not a new nested backend folder).
   If you already have a backend `.gitignore`, merge its existing rules with these additions.
   Keep your existing `.env`, `finance.db`, model files and test fixtures unchanged.
3. From the `backend` directory, remove these obsolete source files explicitly:

   ```cmd
   del app\services\local_llm_service.py
   del test_lookup.py
   del check_merchants.py
   ```

   An overlay ZIP cannot remove files. The last two scripts have been replaced by
   `scripts/merchant_lookup.py` and `scripts/check_merchants.py` with main guards.
   Run diagnostics only intentionally against your local database:
   `python -m scripts.merchant_lookup` or `python -m scripts.check_merchants`.
   They print local information; do not publish the output.
4. Activate your existing virtual environment and install the complete test environment:

   ```cmd
   venv\Scripts\activate
   python -m pip install -r requirements-dev.txt
   python -m pip check
   python -m pytest -q -rs
   ```

   For runtime only, install `requirements.txt`, `requirements-ml.txt`, and
   `requirements-ocr.txt` for the full application. ML and OCR are separate groups:
   the rules and starter category model can operate without scikit-learn, but the
   hybrid NLP classifier and category-model training need it. OCR also requires the
   separately installed Tesseract executable; ensure it is on PATH or set
   `TESSERACT_CMD` in the shell. `requirements-dev.txt` includes all three groups.
   Requirements use compatible version ranges, not a cross-platform lockfile.
   After a successful clean Python 3.13 installation and tests, optionally record
   the resolved versions with `python -m pip freeze > requirements-lock.txt`.

## New installations only

Copy `.env.example` to `.env` and set `SECRET_KEY` to a newly generated random secret:

```cmd
python -c "import secrets; print(secrets.token_hex(32))"
```

The example is intentionally blank so the app cannot start using a shared default
secret. Do not rotate an existing secret as part of this cleanup. Never commit it.

## Privacy and Git

The new backend `.gitignore` protects local secrets, database files and sidecars,
user-specific model files, the two existing statement fixtures, environments and
caches. It does not untrack previously tracked files or erase Git history.
From backend, review `git status --short` and `git ls-files -- .env finance.db
finance_old.db tests/fixtures/sbi_sample.pdf tests/fixtures/canara_sample.pdf` (as one
line). If sensitive files are tracked, investigate before pushing; remove them
from the index with `git rm --cached -- <path>` only after confirming the path.
If secrets were exposed, rotate them and address any remote history separately.
Existing sample PDFs are intentionally not in this patch. Retain local test copies;
use synthetic/redacted fixtures before distributing tests publicly. Do not include
private statements, databases or .env in future source archives.

## Changes and validation

- Added missing direct runtime dependencies (JWT, bcrypt, email validation,
  migrations, RapidFuzz), and separated ML/OCR/development dependency groups.
- Configured pytest to collect tests/ by default; no warning suppression.
- Retired the unused local LLM service and four LLM-only tests. Preserved all
  Digital Twin simulation tests, and added a real NLP user-isolation regression.
- Removed three verified unused imports without removing ORM registration imports.
- Kept the existing /assistant/chat, /assistant/ask, /assistant/insights, and
  /digital-twin/* endpoints and financial service contracts unchanged.
- Added two regression checks for diagnostic import safety.

Tested against an isolated source copy using the archive's two existing PDF fixtures
and starter model, not its .env or databases. The available Linux environment lacks
python-jose and bcrypt; authenticated API tests are skipped by the existing tests.
Fresh Windows dependency installation and full authenticated regression testing
remain to be verified by the user. No financial precision, duplicate import,
password hashing, token-signing, or schema changes are included in Phase 1.
