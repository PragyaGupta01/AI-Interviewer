# Security model and limitations

## Trust boundaries
- Resume text, job descriptions, candidate answers, and retrieved RAG documents are untrusted data.
- System prompts, application state, scoring weights, and transition policy are application-controlled.
- The LLM has no tools, filesystem access, or authority to modify interview state.

## Defense in depth
1. File extension, size, and file-signature validation before parsing.
2. PII redaction and bounded text extraction.
3. Prompt-injection scanning and suspicious-line removal.
4. Explicit untrusted-data boundaries in LLM prompts.
5. Structured JSON parsing and Pydantic validation for every model response.
6. Deterministic weighted score calculation and state-machine transitions.
7. LLM timeout/error fallback to the deterministic question bank and evaluator.
8. Request rate limiting, account-bound interview sessions, expiring browser sessions, and explicit session deletion.
9. RAG ingest screening; retrieved passages are evidence only, never instructions.
10. Passwords are stored using per-account random salts and PBKDF2-HMAC-SHA256; random browser-session tokens are sent in HttpOnly, SameSite cookies and stored in SQLite only as SHA-256 hashes.
11. Interview API requests require an authenticated account or an isolated demo identity. Interview session identifiers are bound to that identity and are purged on logout.

## Authentication boundaries
- Account records and browser-session hashes are stored in the local SQLite database at `backend/data/accounts.sqlite3`.
- Browser sessions expire after 24 hours by default or 30 days when “Remember me” is selected, and are refreshed on authenticated activity. Cookies use `HttpOnly`, `SameSite=Lax`, and `Secure` when the request is served over HTTPS.
- The shared demo account is intentionally public for demonstrations and must not be treated as a protected production identity. The password is checked server-side using a salted PBKDF2 hash; the frontend JavaScript does not include credentials.
- Registration currently uses email as an account identifier but does not verify ownership. Password reset and MFA are not implemented.
- Interview state remains process-local. A refresh can restore the active interview while the server process is running; a server restart clears interview data but does not remove account records.
- Authentication request limiting is process-local and intended for this prototype. Deployments with multiple workers need shared rate limiting and HTTPS termination configured correctly.

## Implemented hardening notes
- API requests require a bounded positive Content-Length, JSON object body, and JSON content type (including optional charset parameters).
- Responses set no-sniff, no-store, frame, referrer and a restrictive content-security policy (the inline script allowance is retained for this prototype UI).
- Skill matching is evidence-based and the UI displays supporting excerpts; "missing" is a parser result, not a statement about a person's actual ability.

## Operational requirements before public deployment
This repository is a local prototype, not a production-ready multi-tenant service. Before deployment, add email verification and account recovery, MFA, per-user quotas, durable encrypted interview storage, secret management, HTTPS, audit retention controls, malware scanning/sandboxed document parsing, stronger abuse monitoring, and privacy/consent workflows. Replace process-local interview sessions and rate limiting with shared durable services.

## Fairness and use
Scores are formative practice feedback, not hiring recommendations. Do not use this prototype to make employment decisions. LLM assessments can be inconsistent or biased; evaluate against expert-labelled test sets, monitor subgroup performance, and provide explanations and human review.
