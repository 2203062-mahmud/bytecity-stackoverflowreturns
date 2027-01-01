# Byte City: Mission 02 · Golden Hour — Master Test Suite

Complete test-day suite for Tanjid's team in the RUET CSE Fest 2K27 AI Hackathon Final.  
**Requires:** Python 3.9+ and `requests` (`pip install requests`). No Docker required.

## Files in This Package

| File | Purpose |
|---|---|
| `MASTER_TEST_PLAN.md` | Step-by-step test-day process mapped to Section 12 judging marks & optional tasks |
| `HIDDEN_CASES.md` | 42 hidden-style Evaluator scenarios (`HC-01..HC-42`) citing exact `openapi.json` fields |
| `JUDGE_CHECKLIST.md` | Judge scoring rubric, Top-10 presentation rubric, submission gates & Q&A prep |
| `run_final_tests.py` | Direct Event API attack harness (34 checks) + optional Front-End/Portal security & log privacy probe |
| `HARNESS_CATALOG.md` | Reference catalog for every check in `run_final_tests.py` |
| `portal_routes.example.json` | Configurable route template for `--suite portal` |
| `mock_city.py` | Standalone Mock Byte City server implementing OpenAPI 3.1.0 with fault injection & scenario grading |
| `scenarios/S01..S06.json` | 6 fictional end-to-end scenarios covering multi-bank tracing, attacks, faults, rules, notices & isolation |
| `dummy_backend.py` | Tiny reference backend used to self-test the harness and mock server |

---

## Quick Commands Once URLs Are Ready

### 1. Quick Smoke Check (Auth, No Redirect, <5 s ACK)
```bash
python run_final_tests.py --event-url "<EVENT_URL>" --city-key "<CITY_KEY>" --suite smoke
```

### 2. Full Event API Attack Harness (34 Checks + Latency Stats)
```bash
python run_final_tests.py --event-url "<EVENT_URL>" --city-key "<CITY_KEY>" --suite api --report-dir reports
```

### 3. Front-End / Portal Security & Private Logs Probe
First copy `portal_routes.example.json` -> `portal_routes.json` and set your real API routes, then run:
```bash
python run_final_tests.py \
  --frontend-url "<FRONTEND_URL>" \
  --portal-api-base "<PORTAL_API_BASE>" \
  --admin-creds "<ADMIN_USER>:<ADMIN_PASS>" \
  --bcb-creds "<BCB_USER>:<BCB_PASS>" \
  --neon-creds "<NEON_USER>:<NEON_PASS>" \
  --portal-config portal_routes.json \
  --log-path "<PATH_TO_BACKEND_LOGS>" \
  --suite portal \
  --report-dir reports
```

### 4. End-to-End Mock Byte City Scenarios (No Docker Needed)
Point your backend's `CITY_URL` to `http://127.0.0.1:18027` and `CITY_KEY` to `mock-city-key-2027`, then run:
```bash
python mock_city.py \
  --port 18027 \
  --event-url "<EVENT_URL>" \
  --city-key "mock-city-key-2027" \
  --scenarios scenarios \
  --speed 2 \
  --report-dir reports/mock
```
