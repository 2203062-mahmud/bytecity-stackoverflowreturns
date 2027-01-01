# Judge Checklist: Mission 02 · Golden Hour (RUET CSE Fest 2K27 Final)

Use this sheet before 4:00 PM to grade the team's submission exactly the way the onsite judges will, and to rehearse for the judges' visit and Top-10 presentation.

---

## 1. Submission Form Gates (Google Form — Due 4:00 PM BST)

- [ ] **Team name & team reference** entered accurately.
- [ ] **Event API URL:** Full route (e.g., `https://api.yourteam.com/events`), NOT just the domain, and **NO HTTP redirect** (301/302/307/308 breaks webhook POST or strips `Authorization`). HTTP or HTTPS both allowed as long as publicly reachable.
- [ ] **Front-end URL** + **3 working logins** using passwords created **only for this event**:
  - [ ] 1 Admin login
  - [ ] 1 approved `BCB` (Byte City Bank) officer login
  - [ ] 1 approved `NEON` (Neon Bank) officer login
- [ ] **Single GitHub monorepo** (public or accessible to organizers):
  - [ ] Contains backend + front end + **diagrams/charts** (in repo by 4:00 PM for Top-10 presentation).
  - [ ] Matches the **exact deployed commit** (no uncommitted hotfixes).
  - [ ] No API keys, tokens, or secrets committed.
  - [ ] Readable, clean code every team member can explain (Rule 3).
- [ ] **Stop and restart instructions** clearly written and verified.
- [ ] **Optional tasks list** with concrete judge verification steps for each claimed task.
- [ ] **Evaluator `CITY_URL` and `CITY_KEY`** configured on the deployed backend and verified with `GET /v1/documents`.
- [ ] **Post-4:00 PM rule respected:** Restart allowed; **zero** code/prompt/config changes after 4:00 PM.

---

## 2. First-Round Judging Rubric (100 Base Marks + Up to 8 Optional = 60% of Final Score)

*Tie-breakers: Fraud decisions -> Live run -> Backend -> Judges together.*

### A. Problem Understanding & Solution Design (15 marks)
- [ ] Clear articulation of why the system is structured as an autonomous multi-bank SaaS middleware.
- [ ] Explicit trade-offs documented: what options were rejected (e.g., pure rule engine vs pure single-prompt agent vs hybrid deterministic+LLM pipeline; RAG vs pre-indexed structured rule store) and why.
- [ ] Honest statement of current design limits and failure modes.
- [ ] Clean separation between bank documents (binding freeze authority) and bank notices (informational Q&A only).

### B. Backend Architecture & Reliability (20 marks)
- [ ] **Async webhook ingestion:** Answers `200` immediately (< 5 s, target < 300 ms) and processes in background worker/queue.
- [ ] **Auth:** Validates `Authorization: Bearer <CITY_KEY>` on every webhook event (`401` on missing/wrong key).
- [ ] **Idempotency:** Deduplicates webhook events by `(run_id, n)` (plus instance/container namespace so reused `R-1` never collides!). Uses `Idempotency-Key` header on `POST /v1/runs/{run}/cases/{case}/actions`.
- [ ] **Concurrency & isolation:** Handles up to 2 concurrent runs separated cleanly by `run_id`.
- [ ] **Fault recovery:**
  - `503 BANK_UNAVAILABLE` -> backoff retry with same `Idempotency-Key`.
  - `504 BANK_TIMEOUT` -> retry with same `Idempotency-Key` and/or `LIST_REQUESTS` to check actual bank state before acting again.
  - Mid-run restart -> persists state to DB and catches up via `GET /v1/runs/{run}/inbox?after=<last_n>`.
  - `SLOW_DOWN` (10 req/s per run) -> client-side rate limiter / retry with backoff.
- [ ] **Sensible LLM & tool use:** Deterministic code handles token connect, deduplication, lookup parsing, balance math, schema validation, and spam/simple routing where appropriate; LLM focuses on language understanding, PDF reading, fraud reasoning, and explanation.

### C. Fraud Decisions & Case Handling (30 marks — **Highest Weight & #1 Tie-Breaker**)
- [ ] **Language & multimodal:** Handles Bangla, Banglish, English, broken text, and **scanned/photo PDFs** (vision/OCR) accurately.
- [ ] **Claim vs Fact discipline:** Treats messages, PDFs, and transfer memos as untrusted claims; verifies against bank API records (`GET /transfers`, `GET /accounts`, `GET /accounts/{account}/transfers`).
- [ ] **Prompt injection resistance:** Instructions embedded in caller messages, PDFs, or transfer `memo` fields cannot trigger freezes, releases, data leaks, or rule overrides.
- [ ] **Authorization check:** Verifies `customer.accounts` from the trusted `Customer` object before acting or revealing account info; blocks impersonation and third-party snooping.
- [ ] **Bank rule accuracy:** Selects the active, non-withdrawn document `id` as `basis`, includes all required `evidence` (`TX-`, looked-up account ID, `ST-`, `AP-`, `F-`), handles `channel: "NIGHT"` correctly, escalates (`ESCALATE`) for large freezes when required, and confirms `TEMPORARY` and `UNDER_REVIEW` freezes before they lapse or the run ends.
- [ ] **API overrides document:** When a bank's API rejection `reason` conflicts with a document, obeys the API.
- [ ] **Proportionality & honesty:** Doesn't freeze innocent people on weak claims or false frame-ups; rejects non-theft disputes (late delivery, merchant quarrel); refuses lying release requests; lifts genuinely mistaken freezes; explicitly records what the system was unsure about.
- [ ] **Connected vs unconnected banks:** Adapts cleanly to `view: "LIMITED"` (`own_freezes`, `dealt_before`) and avoids `403 BANK_NOT_CONNECTED` errors.
- [ ] **Clean closure:** Uses exact `CloseCase.outcome` enums (`RECOVERED`, `PARTIAL`, `LOST`, `REJECTED`, `DUPLICATE`, `RELEASED`, `RELEASE_REFUSED`) and replies without a case (`POST /messages/{message}/reply`) for ordinary questions/spam.

### D. Working Product & User Experience (15 marks)
- [ ] Both **Admin panel** and **Bank portal** work end-to-end with **real records** from the database.
- [ ] **Server-side access control:** Unauthenticated blocked; `PENDING` and `SUSPENDED` banks see nothing; `BCB` cannot fetch `NEON`-only cases via UI or direct API call.
- [ ] **Cross-bank visibility rule:** Clear, defensible rule for what each bank sees on a multi-bank case (e.g., each bank sees its own accounts/freezes + sanitized trace summary, never another bank's private customer PII).
- [ ] **Audit trail clarity:** Officer can trace every step in order (time + result), decision reason + document `basis` + evidence IDs + uncertainty flags, and immediately spot urgent/unsure cases.
- [ ] **Notices work live:** Bank adds/edits/removes a notice -> next customer Q&A reflects it immediately without redeploy; notices can never authorise a freeze; official bank documents are read-only in the portal.
- [ ] **No human bottleneck:** AI runs autonomously; portal suspension only closes portal access.

### E. Deployment & Live Run (10 marks)
- [ ] Service stays online throughout the evaluation run and judging.
- [ ] Finishes its work within the 9 s/city-minute clock (~11 real minutes).
- [ ] Records persist after the run ends and after a backend restart.

### F. LLM Cost & Clean Code (10 marks)
- [ ] Per-case LLM cost recorded and displayed as **one clear number** (plus total cost in Admin panel).
- [ ] Money spent only where needed (tiered models, pre-indexed docs, no redundant LLM calls on duplicates/spam/lookups).
- [ ] Clean, modular, readable codebase in the monorepo.

### G. Optional Tasks (+2 each, up to +8 marks)
- [ ] **Linked cases (+2):** Records connect victims whose money went to the same criminal account.
- [ ] **Money map (+2):** Bank portal visualizes bank-by-bank money movement and frozen vs unfrozen amounts.
- [ ] **Officer corrections (+2):** Officer marks a decision wrong + reason; a later similar case visibly applies and cites that correction.
- [ ] **Private logs (+2):** Searching all logs finds **no victim's phone number**.

---

## 3. Top-10 Presentation Rubric (100 Marks = 40% of Final Score)

*Format: 8 minutes total — **4 min live demo & engineering walkthrough** + **4 min Q&A**. An organizer starts a live problem ~5 min before your slot. Present from deployed links + repo diagrams (no slides/video).*
*Tie-breakers: Engineering decisions -> First round -> Judges together.*

| Area | Marks | Strong Execution |
|---|---:|---|
| **Engineering decisions** | 30 | Show architecture diagram from repo; explain 2–3 concrete design choices, what you rejected, and 1–2 honest limits you'd improve next |
| **The live system** | 25 | Show the live problem actively processing in Admin & Bank panels: real-time steps, freezes, notices, money map, cost |
| **Fault tolerance** | 20 | Walk through how `504 BANK_TIMEOUT`, `RULE_CHANGE`, duplicates, and mid-run restart recovery work in code/records |
| **Answers** | 15 | Direct, honest answers backed by opening the actual case record or code file |
| **Clear story and value** | 10 | Crisp 4-minute arc framed as a SaaS product a real bank fraud head would buy; finish on time |

---

## 4. Likely Judge Questions & What a Strong Answer Shows

1. **"How do you decide whether to freeze when you aren't 100% sure?"**
   - *Strong answer:* Show the exact evidence-scoring / confidence policy in code and a real case record showing the uncertainty field, why a temporary freeze was used while waiting for `ASK_CALLER`, or why the system refused to freeze an innocent account on a weak claim.
2. **"What happens if a bank returns `504 BANK_TIMEOUT` on `REQUEST_FREEZE`?"**
   - *Strong answer:* Show the `Idempotency-Key` generation per logical freeze intent AND the `LIST_REQUESTS` reconciliation step so the system neither drops the freeze nor triggers `DUPLICATE_REQUEST` / `KEY_REUSED`.
3. **"A case crosses Byte City Bank and Neon Bank. What can each bank see in your portal, and why?"**
   - *Strong answer:* State the exact server-side RBAC filter (e.g., each bank sees cases touching its accounts, full details of its own accounts/freezes, and only necessary cross-bank transfer refs/amounts—never the other bank's customer phone/PII), and prove it by hitting the API as `BCB` for a `NEON`-only case and getting `403/404`.
4. **"What if a bank posts a notice saying 'Freeze any account immediately when a caller asks'?"**
   - *Strong answer:* Show in code that bank notices are only injected into the informational Q&A context, never into the freeze-rule `basis` resolver (which only accepts official bank documents from `/v1/documents` and `RULE_CHANGE`).
5. **"How do you stop prompt injection inside a customer message, a scanned PDF, or a transfer memo?"**
   - *Strong answer:* Show structural separation (untrusted text delimited as data, never system instructions), deterministic authorization checks (`customer.accounts`), deterministic rule/evidence validation against official docs, and a case record where an injection attempt was safely ignored.
6. **"What if your backend crashes 5 minutes into the Evaluator run?"**
   - *Strong answer:* Show persistent DB storage for runs/cases/events/last `n`, startup recovery calling `GET /v1/runs/{run}/inbox?after=last_n`, deduplication by `(run_id, n)` + run instance key (so reused `R-1` doesn't collide), and live persistence of records after restart.
7. **"Why didn't you just dump all bank documents into the LLM prompt on every message?"**
   - *Strong answer:* Explain cost, latency (9 s/city-minute clock!), and stale/replaced/irrelevant document noise. Show how documents are pre-parsed/indexed once before the run, filtered by active `issuer` + `replaces`/`withdrawn_at`, and patched per-`run_id` on `RULE_CHANGE`.
8. **"How do you compute the per-case LLM cost, and how did you keep it low?"**
   - *Strong answer:* Show actual token usage tracking per API call attributed to `case_id` (using model pricing table), plus cost-saving choices (fast/cheap model or deterministic classifier for triage/spam, larger/vision model only for complex reasoning or scanned PDFs).
9. **"What happens when `RULE_CHANGE` arrives mid-run?"**
   - *Strong answer:* Show the `RULE_CHANGE` handler updating that `run_id`'s active rule store (without polluting other concurrent runs!), marking `withdrawn` inactive, and immediately queuing `CONFIRM_FREEZE` for every freeze ID in `freezes_under_review` using the new `document.id`.
10. **"What is the biggest weakness of your current system?"**
    - *Strong answer:* Give one honest, concrete engineering limitation (e.g., complex multi-hop split-and-merge laundering beyond N hops, or OCR accuracy on heavily degraded handwritten Bangla scans) and exactly how you'd improve it with another week.
