# Phase 3 — Security hardening

This incremental patch is based on `backend (3).zip` plus the Phase 1 and Phase 2 patches. It changes existing backend behaviour only. There are no new packages, schema migrations, new endpoints, deletions, or planned frontend changes.

## Apply

1. Stop the running backend. Privately back up the SQLite database (with the server stopped) and keep the existing `.env`.
2. Extract the ZIP into `finance/backend/`, overwriting the listed source and test files. If you have additional local edits, merge instead of overwriting them.
3. Activate your backend virtual environment and run:

   ```cmd
   python -m pip check
   python -m pytest -q tests/test_security_hardening.py tests/test_ocr_reader.py -rs
   python -m pytest -q -rs
   ```

4. Restart the backend and test login, password change, ordinary PDF import, OCR preview/confirm and cross-user separation. Do not upload your real database or `.env` to Git or share them.

## Changes

- Passwords are checked in UTF-8 bytes at registration, password change and hashing/verification. Inputs exceeding 72 bytes are rejected rather than truncated. New passwords retain the existing eight-character minimum. Existing bcrypt hashes for passwords within 72 bytes still work. For accounts previously registered with a longer password, the database contains only the hash of the truncated prefix: the original suffix cannot be recovered or authenticated. Change such passwords **before** applying this patch if possible. If already locked out, a trusted account recovery/reset procedure is needed; this patch does not add one. It cannot retroactively eliminate the prefix ambiguity of a legacy truncated hash.
- JWT validation requires a valid HS256 signature, an integer expiry strictly in the future, and a canonical positive decimal string subject within SQLite's signed 64-bit range. Existing valid login tokens remain compatible, with the same 60-minute lifetime. The user must still exist in the database. Password changes do not immediately revoke previously issued tokens; they expire normally.
- Empty/whitespace-only `SECRET_KEY` fails startup. Short keys produce a warning, without printing the secret. This preserves existing deployments. Use a strong randomly generated key (at least 32 bytes). If your key is weak or exposed, generate a new one using `python -c "import secrets; print(secrets.token_hex(32))"`, update the existing `.env` privately, restart, and sign in again. Key rotation invalidates all existing access tokens and OCR previews; it does not change passwords or financial records. Do not overwrite `.env` with `.env.example`.
- OCR previews use a versioned HMAC-SHA256 token with a purpose-separated key derived from the server secret. The signature binds the user ID, bank, source file SHA-256 and exact re-extracted rows; the timestamp is signed. Token comparisons are constant-time. A preview expires after 30 minutes. Wrong, unsigned, expired or stale tokens return a new read-only preview. The confirmation field name and JSON structure are unchanged; the token must be treated as opaque. It is not a one-time nonce; repeated valid confirmations inside its validity window still rely on import duplicate handling. Concurrent import races remain Phase 4 work.
- PDF uploads require a PDF header within the first 1024 bytes, in addition to existing file-name and size checks. The normal parser remains responsible for validating content. The existing 10 MB PDF and 5 MB CSV limits are application-level checks after multipart reception, not network-level limits. They do not stop all resource-exhaustion attacks.
- SQLAlchemy hides bound parameter values in errors. Application exception logging records the exception class, method and route template, not exception text, raw paths or tracebacks. Unhandled non-streaming endpoint errors return a generic 500 and retain CORS headers. Import failures log exception classes only; obsolete KLGB debug narration printing and transaction ID logging were removed. Authentication validation errors retain `detail`/`loc`/`msg`/`type` while omitting raw inputs and context (which could echo passwords). Other validation responses are unchanged.

## Verification

- Targeted security + OCR tests: 23 passed.
- Full regression suite: 417 passed, 0 failed, 0 skipped (25.18 seconds).
- Ten new security test cases (including parameterized inputs). The old OCR route mock was adjusted to include a PDF header.
- Tests used synthetic credentials and isolated test databases. The isolated Linux runtime used python-jose 3.5.0 and its pure-Python dependencies recovered from the uploaded environment, plus system bcrypt 4.2.0; these packages are **not** bundled in this patch. Fresh Windows installation and live frontend behaviour still require local verification.

## Remaining security boundaries

This is a targeted hardening pass, not a comprehensive penetration test. A public deployment also needs TLS, login/request rate limits, server/reverse proxy upload limits, access-log controls (e.g. Uvicorn `--no-access-log` if necessary), dependency vulnerability checks, protected files/backups, and a plan for session revocation and account recovery. Access logs and third-party debug logs are outside the application logging changes. Do not expose the current local-development server to the public internet without reviewing these controls. SQLite is not encrypted at rest by this patch. HMAC tokens prove the server issued a preview, not that a person actually examined each row. Financial simulations and all existing modules remain unchanged.

Next phase: database and API performance optimization, with measured query counts and latency, plus safe concurrent statement import handling.
