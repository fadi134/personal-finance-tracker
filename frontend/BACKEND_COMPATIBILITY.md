# Backend compatibility update (Phase 16 base)
- Registration and password change enforce 72 UTF-8 bytes without truncating input; minimum 8 Unicode code points retained.
- OCR tokens are opaque. A returned preview replaces the previous one and resets verification. On confirmation conflict/recognized expiry, request a fresh preview manually. PDF success requires explicit confirmation_required=false; CSV retains its existing response contract.
- Database contention and OCR unavailability are distinguished using backend detail message/code; unknown 503 remains generic. Retry is manual, with the original confirmation or CSV skip mode retained where applicable.
- Structured backend errors and status-specific fallbacks are displayed. Existing global 401 session handling remains unchanged.
- Updated backend source was not supplied; behavior is based on the requested contract and the older backend archive. Live integration and production build must be verified locally.
