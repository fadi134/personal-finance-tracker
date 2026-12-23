# Backend v1.0 architecture and API reference

FastAPI routes validate Pydantic inputs and use SQLAlchemy sessions on local SQLite. JWT HS256 authentication (PyJWT) derives the current user from a signed token and a database lookup; protected routes scope access to that user. Bcrypt protects passwords, not transaction data at rest. Keep the server loopback-only in the desktop deployment. This is not an encrypted database or a production network security review.

## Data flow

CSV / bank PDF -> parser / optional local Tesseract OCR -> statement validation and OCR confirmation -> serialized duplicate-aware import and manual matching -> categorization (rules, memory, merchant dictionary, optional lightweight model) -> transaction ledger. Dashboard and budget services aggregate the ledger. Expense prediction uses historical monthly observations and simple adaptive model selection. The Digital Twin uses cash-flow history, recurring behaviour and projections; simulations do not persist changes. The NLP service identifies supported intents and entities, calls deterministic financial tools, and returns template responses. ML fallback is advisory and can request clarification. No LLM or external AI service is needed. On-device processing requires the backend and data to remain on that device.

## Routes

All protected calls use `Authorization: Bearer <access_token>`. Registration accepts JSON; login is form-urlencoded with `username` containing the email. FastAPI's generated `/docs` and `/openapi.json` are the authoritative detailed schemas.

| Method | Route | Purpose |
|---|---|---|
| GET | / | Health message |
| POST | /auth/register | Create user |
| POST | /auth/login | Issue access token |
| GET | /auth/me | Current user |
| PUT | /auth/change-password | Change password |
| GET, POST | /transactions/ | List / create transactions |
| GET | /transactions/categories | List categories |
| GET | /transactions/review-groups | Review grouped suggestions |
| POST | /transactions/review-groups/apply | Apply review group |
| GET | /transactions/categorization-report | Categorization coverage report |
| POST | /transactions/recategorize | Re-run categorization |
| GET | /transactions/spot-check | Automatic answer review |
| POST | /transactions/spot-check/confirm | Confirm review |
| GET | /transactions/corrections | Correction log |
| GET | /transactions/corrections/summary | Correction summary |
| POST | /transactions/suggest-category | Category suggestion |
| POST | /transactions/bulk-edit | Edit selected categories |
| POST | /transactions/bulk-delete | Delete selected records |
| GET, PUT, DELETE | /transactions/{transaction_id} | Read / update / delete |
| GET | /transactions/{transaction_id}/editable | Edit values |
| POST | /transactions/{transaction_id}/preview | Preview edit impact |
| POST | /import/csv | Multipart CSV, optional skip_invalid query |
| POST | /import/pdf | Multipart PDF, bank, optional password and OCR token |
| GET | /dashboard/summary | Financial totals |
| GET | /dashboard/categories | Spending categories |
| GET | /dashboard/income-categories | Income categories |
| GET | /dashboard/monthly | Monthly expense totals |
| GET | /dashboard/recent | Recent transactions |
| GET | /dashboard/analytics | Advanced financial analytics |
| GET | /dashboard/expense-prediction | Forecast (months 1–3) |
| GET | /budgets/categories | Budget categories |
| GET, POST | /budgets | List / create budgets |
| GET | /budgets/history | Budget history |
| GET, PATCH, DELETE | /budgets/{budget_id} | Read / update / delete |
| GET | /digital-twin/profile | Financial state |
| POST | /digital-twin/simulate | Hypothetical financial scenario |
| GET | /assistant/insights | Financial insights |
| POST | /assistant/ask | Existing rule-based questions |
| POST | /assistant/chat | Hybrid lightweight NLP |

Example structured simulation body: `{"months":6,"category_change_percent":{"Food & Dining":-20},"starting_savings":50000}`. Use exact supported category names; check OpenAPI and category endpoint. The starting savings amount is user-supplied, not verified bank balance. English single-turn NLP and structured simulations have different scenario coverage. Neither forecasts nor simulations guarantee actual future results.

## Boundaries

PDF support depends on the installed parser registry and layout; OCR confirmation does not guarantee extraction accuracy. Inspect preview and actual transactions. Transfer/refund/reimbursement semantics follow current accounting policies. No account balance/net worth model, live banking connection, arbitrary SQL assistant, or persistent simulation writes. The existing API exposes correction routes even if a frontend chooses not to display them. API documentation reflects actual backend routes rather than frontend menus.
