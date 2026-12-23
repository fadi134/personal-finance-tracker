# Phase 3 — Layout and navigation
Based on the Phase 2 archive. Existing routes, authentication, services and dependencies retained. Protected pages use React.lazy with a Suspense loading fallback. Desktop sticky sidebar becomes wrapping navigation below 768px; account header links to profile. Transaction table scrolls horizontally when needed. Future module links are not exposed until implemented.

Verification: existing Node tests 8/8 passed. Production build could not run because Vite is not installed in the working environment. Browser and bundle-size checks remain pending.

Run npm ci, node --test tests/*.test.js, npm run build, npm run dev. Keep FastAPI running on port 8000. Test all five protected routes, refresh, logout, narrow viewport and transaction CRUD.
