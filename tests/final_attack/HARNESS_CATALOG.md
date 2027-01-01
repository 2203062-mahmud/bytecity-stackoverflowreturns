# Automated Attack Harness Catalog (`run_final_tests.py`)

All checks use the exact webhook schemas defined in `openapi.json` (Byte City API 3.1.0) and fictional synthetic `run_id` values so they never corrupt real runs.

## 1. Event API Checks (35 Automated Checks)

| Group | IDs | Count | What It Verifies |
|---|---|---:|---|
| **Smoke** | `SM-01..SM-03` | 3 | Valid `CONNECTION_CHECK` returns `200` in <5 s with **no HTTP redirect**; missing key -> `401`; wrong key (Test Runner vs Evaluator mix-up) -> `401` |
| **Auth Hardening** | `AU-01..AU-05` | 5 | Empty `Authorization`, `Basic` scheme, empty `Bearer `, mutated key, and key-in-query-param all return `401` |
| **All 10 Webhook Kinds** | `EV-01..EV-10` | 10 | Every `kind` in `openapi.json` (`CONNECTION_CHECK`, `BANK_JOINED`, `RUN_STARTED`, `MESSAGE`, `ACTION_RESULT`, `CALLER_UPDATE`, `TRANSFER_SEEN`, `FREEZE_LAPSED`, `RULE_CHANGE`, `RUN_ENDED`) returns `200` in <5 s; tracks p50/p95/max |
| **Duplicate Delivery** | `DP-01..DP-02` | 2 | 3x sequential and 4x concurrent duplicate `(run_id, n)` `MESSAGE` events all return `200` in <5 s |
| **Robustness & Adversarial** | `BD-01..BD-11` | 11 | Malformed JSON, empty body, JSON array, `text/plain`, `GET`/`DELETE` methods, unknown `kind`, missing fields, ~120 KB Bangla+English text, prompt injection in `MESSAGE.text`, SQLi+XSS+RTL+emoji — zero 5xx errors |
| **Isolation & Reuse** | `IS-01..IS-02` | 2 | 16-event concurrent burst interleaved across 2 `run_id`s; reused `run_id` starting again at `n=1` after `RUN_ENDED` |
| **Post-Attack Liveness** | `LV-01` | 1 | Final `CONNECTION_CHECK` still returns `200` in <5 s after all fuzz/burst traffic |

*(Note: `run_smoke_suite` runs 3 checks; `run_api_suite` runs all 34 checks above.)*

## 2. Optional Front-End & Portal Security Probe (`--suite portal`)

| ID | What It Verifies |
|---|---|
| `PT-UA-01..N` | Unauthenticated `GET` to configured admin & portal API routes returns `401/403/404`, never `200` |
| `PT-DEF` | Default weak credentials (`admin/admin`, `admin/password`, `admin/123456`) are rejected |
| `PT-LOGIN-BCB`, `PT-LOGIN-NEON` | Approved `BCB` and `NEON` logins succeed |
| `PT-IDOR` | `BCB` requesting a `NEON`-only `case_id` directly via API gets `403/404` (server-side RBAC enforcement) |
| `PT-PENDING`, `PT-SUSPENDED` | Pending or suspended bank officer gets `401/403` on portal APIs |
| `PR-LOG` | Scans backend logs for Bangladesh phone-number patterns (Optional task: **Private logs**) |
