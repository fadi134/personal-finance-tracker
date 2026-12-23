# Phase 15 — Reliability audit
Compared service HTTP methods and paths with uploaded backend route declarations. Fixed transaction list truncation: backend defaults to 200 rows, now retrieves pages of 1000 before existing client-side filtering. Duplicate IDs during offset pagination cause a retry error instead of silently duplicating rows. Concurrent changes can still cause omissions; no snapshot API exists. Large histories require more memory and requests. Removed raw Axios error logging from transaction components to avoid exposing request headers and financial payloads in console logs. JWT storage remains unchanged (localStorage, XSS exposure remains). No backend changes.

Run `npm ci`, `node --test tests/*.test.js`, `npm run build`, `npm run dev`. Build was blocked here by missing Vite. Live checks below remain required; use a disposable test account/database.

- Login/logout, expired token, two accounts with isolated records, protected routes.
- Create/edit/delete transactions, import >200 rows, search oldest records, compare totals against analytics for identical periods.
- Import duplicate CSV/PDF, invalid rows, protected PDF and OCR if available.
- Confirm merchant groups, spot check, preview/apply recategorization; confirmed categories remain protected.
- Create/edit/delete budgets; compare net expenses for same month with analytics.
- Compare forecast and twin baseline; run what-if and verify transaction count unchanged.
- Ask supported/unsupported NLP questions; navigate with chat open, logout and confirm history cleared.
- Disconnect backend, retry, rapid clicks, mobile layout, browser console/network errors.
- Run backend pytest in its existing environment; do not use production financial records for destructive tests.
