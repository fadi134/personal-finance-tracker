# Phase 1 – frontend foundation

Replace the frontend source with this archive (back up your existing folder first). Backend unchanged. From frontend, run `npm ci`, `npm run dev`, and open the Vite URL. Start FastAPI on port 8000 as usual. Copy `.env.example` to `.env.local` only if overriding defaults. Production hosting must proxy `/api` to FastAPI with the prefix removed, or set VITE_API_BASE_URL at build time and configure backend CORS.

Changes: remove dashboard import-time requests; reuse dashboard/profile services; configure same-origin Vite proxy; preserve public authentication errors and guard stale 401 responses; use email for login as required by backend; show login errors and disable submit while pending; normalize FastAPI validation errors in login/register.

Verification: `node --test tests/*.test.js` and syntax checks of changed JS modules passed. Full build and live integration not verified: dependency cache incomplete in this environment. Run `npm run build` locally and verify invalid login, valid email login, dashboard, logout, expired session, registration validation and imports. Existing JWT localStorage strategy retained for now. No backend files or dependencies changed.
