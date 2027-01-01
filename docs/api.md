# API reference

**Status: design contract.** The event API, health check and portal API are built. Backend and front end both follow this file; if the code must differ, change this file in the same commit.

| Part | What it covers | Who uses it |
| --- | --- | --- |
| [A. Our API](#part-a-our-api) | The endpoints we build | Byte City sends events; our front end calls the rest |
| [B. Byte City API](#part-b-byte-city-api-we-call) | The endpoints our backend calls | `backend/app/city/` only |

Related: [architecture](../proposed_architecture.md), [bank rules](bank-rules.md).

---

# Part A: Our API

## 1. All endpoints

Access: **City** = Byte City's key, **Public** = no login, **Any** = any signed-in user, **Admin** = our company, **Officer** = approved officer of a bank that isn't suspended.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| `POST` | `/events` | City | Receive every Byte City event |
| `GET` | `/healthz` | Public | Is the service alive? |
| **Accounts** | | | |
| `POST` | `/api/auth/signup` | Public | Bank officer asks for access |
| `POST` | `/api/auth/login` | Public | Sign in |
| `POST` | `/api/auth/logout` | Any | Sign out |
| `GET` | `/api/auth/me` | Any | Who am I, and what is my status? |
| **Admin** | | | |
| `GET` | `/api/admin/banks` | Admin | Banks, portal status and officers |
| `POST` | `/api/admin/officers/{officer_id}/approve` | Admin | Approve an officer |
| `POST` | `/api/admin/officers/{officer_id}/reject` | Admin | Reject an officer |
| `POST` | `/api/admin/banks/{bank}/suspend` | Admin | Close a bank's portal |
| `POST` | `/api/admin/banks/{bank}/reinstate` | Admin | Open it again |
| `GET` | `/api/admin/overview` | Admin | Totals across all banks |
| `GET` | `/api/admin/failures` | Admin | What failed |
| `GET` | `/api/admin/costs` | Admin | LLM cost, total and per case |
| **Runs and cases** | | | |
| `GET` | `/api/runs` | Admin, Officer | List runs |
| `GET` | `/api/cases` | Admin, Officer | List cases |
| `GET` | `/api/cases/{case_id}` | Admin, Officer | One case |
| `GET` | `/api/cases/{case_id}/timeline` | Admin, Officer | Every step, in order |
| `GET` | `/api/cases/{case_id}/money-map` | Admin, Officer | Where the money went |
| `GET` | `/api/cases/{case_id}/links` | Admin, Officer | Related cases |
| `GET` | `/api/cases/{case_id}/corrections` | Admin, Officer | Corrections saved on this case |
| `POST` | `/api/cases/{case_id}/corrections` | Officer | Mark a decision as wrong |
| `GET` | `/api/freezes` | Admin, Officer | List freezes |
| **Notices and documents** | | | |
| `GET` | `/api/notices` | Officer | My bank's notices |
| `POST` | `/api/notices` | Officer | Add a notice |
| `PUT` | `/api/notices/{notice_id}` | Officer | Replace a notice |
| `DELETE` | `/api/notices/{notice_id}` | Officer | Remove a notice |
| `GET` | `/api/documents` | Admin, Officer | List bank documents (read only) |
| `GET` | `/api/documents/{document_id}` | Admin, Officer | Read one |
| `GET` | `/api/documents/{document_id}/file` | Admin, Officer | Its PDF |

There is deliberately **no endpoint to approve, place or release a freeze**: no case may wait for a click.

## 2. Conventions

- JSON in UTF-8. Money is a whole number of Taka. Times are ISO 8601 with offset: `2027-01-01T23:10:00+06:00`.
- Fields ending in `_at` are **city time**. Fields ending in `_real` are real-world time.
- Bank ids: `BCB`, `DOEL`, `NEON`, `OHB`, `SKY`.
- `case_id` and `run_id` in our API are **our own UUIDs**, because Byte City can reuse `R-1` and `K-1`. Theirs appear as `city_run_id` and `city_case_id`.
- Pages refresh by polling every 2 seconds.

### Sign-in

Login sets a session cookie: `HttpOnly`, `SameSite=Lax`, and `Secure` when online. The front end never handles a token. Requests that change data must have a matching `Origin` header.

### Lists

`?limit=` (default 20, maximum 100) and `?offset=`.

```json
{"items": [], "total": 45, "limit": 20, "offset": 0}
```

The timeline is not paged. It returns every step. `after` only skips steps the page already has.

### Errors

The same shape as Byte City's, so there is only one to learn.

```json
{"error": "INVALID_VALUE", "message": "The field 'bank' must be a known bank id.", "field": "bank"}
```

| Status | `error` | When |
| ---: | --- | --- |
| 400 | `INVALID_JSON`, `MISSING_FIELD`, `INVALID_VALUE` | Bad request |
| 401 | `NOT_SIGNED_IN`, `WRONG_LOGIN`, `WRONG_KEY` | No session, bad login, or bad city key |
| 403 | `NOT_APPROVED` | Officer is still waiting, or was rejected |
| 403 | `BANK_SUSPENDED` | The bank's portal is closed |
| 403 | `FORBIDDEN` | Wrong role |
| 404 | `NOT_FOUND` | Doesn't exist, **or this bank may not know it exists** |
| 409 | `CONFLICT` | For example, the email is already used |
| 429 | `SLOW_DOWN` | Too many wrong login attempts |
| 500 | `SERVER_ERROR` | Our fault. The details are only in our logs |

## 3. Event API

### `POST /events`

The full URL of this route is what we submit. Header: `Authorization: Bearer <CITY_KEY>`.

Every event has `run_id`, `n`, `kind` and `at`. The other fields depend on `kind`: see [section 11](#11-events-we-receive).

```json
{"run_id": "R-1", "n": 6, "kind": "MESSAGE", "at": "2027-01-01T23:10:00+06:00", "id": "MSG-909", "bank": "BCB",
 "customer": {"id": "C-118", "name": "Rahima Khatun", "accounts": ["BC-1029", "DW-0300"]},
 "text": "bhai amar account theke 85 hajar taka chole gese!!", "transfer_ref": "TX-7043816", "attachments": []}
```

| Answer | When |
| --- | --- |
| `200 {"ok": true}` | Saved, or already had it. Work starts afterwards |
| `401 WRONG_KEY` | Key missing or wrong |
| `400` | Not JSON, or a common field is missing |
| `500` | Couldn't save it, so Byte City will send it again |

- Must answer within 5 seconds. It only checks the key and saves.
- An unknown `kind` is saved and answered with `200`, then shown in failures.
- `CONNECTION_CHECK` is answered with `200` and not processed.

### `GET /healthz`

`200 {"status": "ok", "database": "ok"}`, or `503` if the database can't be reached.

## 4. Accounts

### `POST /api/auth/signup`

```json
{"name": "Nadia Islam", "email": "nadia@neon.example", "password": "at-least-10-characters", "bank": "NEON"}
```

`201 {"officer_id": "…", "status": "PENDING"}`. The officer sees nothing until an admin approves them, **even if their bank already has other approved officers**. Nobody can sign up as an admin; that account is created from environment variables.

### `POST /api/auth/login`

`{"email", "password"}` returns the same body as `/me` and sets the cookie. A wrong email and a wrong password give the same `401 WRONG_LOGIN`.

Pending and suspended users **can** sign in, so the page can explain their status. Every data endpoint still answers `403`.

### `GET /api/auth/me`

```json
{"user_id": "…", "name": "Nadia Islam", "role": "OFFICER", "bank": "NEON", "status": "APPROVED", "bank_suspended": false}
```

`role`: `ADMIN`, `OFFICER`. `status`: `PENDING`, `APPROVED`, `REJECTED`. For an admin, `bank` is `null`.

### `POST /api/auth/logout`

`204`, and the session ends on the server.

## 5. Admin

### `GET /api/admin/banks`

```json
{"items": [{
  "bank": "NEON", "name": "Neon Bank", "portal_status": "ACTIVE", "connected_in_latest_run": true,
  "open_cases": 2, "active_freezes": 3,
  "officers": [{"officer_id": "…", "name": "Nadia Islam", "email": "nadia@neon.example", "status": "PENDING", "created_at_real": "2027-01-01T11:02:00+06:00"}]
}]}
```

`portal_status`: `NONE` (no approved officer), `ACTIVE`, `SUSPENDED`.

### Approve, reject, suspend, reinstate

No body needed, except an optional `{"reason": "…"}` for reject and suspend. Each returns the updated bank. Repeating a call is harmless.

Suspending takes effect on the officer's **next request**. The AI keeps working on that bank's cases.

### `GET /api/admin/overview?run_id=`

Without `run_id`, the latest run is used. Before the first run, or when `run_id` is unknown, the answer is `404 NOT_FOUND`.

```json
{"run_id": "…", "city_now": "2027-01-01T23:24:00+06:00", "status": "RUNNING",
 "cases": {"open": 3, "closed": 5, "unsure": 1},
 "outcomes": {"RECOVERED": 2, "PARTIAL": 1, "LOST": 0, "REJECTED": 1, "DUPLICATE": 1, "RELEASED": 0, "RELEASE_REFUSED": 0},
 "money": {"stolen": 310000, "frozen": 220000, "cashed_out": 50000},
 "failures": 2, "llm_cost_usd": 0.0831,
 "banks": [{"bank": "NEON", "cases": 4, "frozen": 90000, "last_error_at": null}]}
```

### `GET /api/admin/failures?run_id=&type=`

```json
{"items": [{"id": "…", "at": "2027-01-01T23:15:00+06:00", "type": "BANK_TIMEOUT", "bank": "DOEL", "case_id": "…",
  "summary": "No answer to a freeze request", "recovered": true, "recovery": "Found in LIST_REQUESTS and adopted"}],
 "total": 1, "limit": 20, "offset": 0}
```

`type`: `BANK_TIMEOUT`, `BANK_UNAVAILABLE`, `ACTION_REJECTED`, `LLM_FAILED`, `FREEZE_LAPSED`, `INTERNAL`.

### `GET /api/admin/costs?run_id=`

Same run choice as overview. Before the first run, or when `run_id` is unknown, the answer is `404 NOT_FOUND`.

```json
{"total_usd": 0.0831, "cases_usd": 0.0612, "no_case_usd": 0.0031, "shared_usd": 0.0188,
 "by_model": [{"model": "…", "calls": 21, "input_tokens": 40210, "output_tokens": 6120, "cost_usd": 0.0344}],
 "by_case": [{"case_id": "…", "city_case_id": "K-1", "calls": 3, "cost_usd": 0.0102}]}
```

`no_case_usd` is for messages that needed only a reply. `shared_usd` is for preparing documents, which belongs to no single case. Costs are estimates from token counts.

## 6. Runs and cases

### `GET /api/runs`

```json
{"items": [{"run_id": "…", "city_run_id": "R-1", "status": "RUNNING", "starts_at": "…", "ends_at": "…",
  "city_now": "2027-01-01T23:24:00+06:00", "seconds_per_minute": 9,
  "connected_banks": ["BCB", "DOEL", "NEON", "OHB"], "case_count": 8}], "total": 1, "limit": 20, "offset": 0}
```

- `city_now` is the run's current city time. Officers need it for a live countdown on a temporary freeze. Before the clock starts, and after the run ends, it is the last known city time. With no runs yet, `items` is empty.
- For an officer, `case_count` includes only cases they may see.

### `GET /api/cases`

| Filter | Values |
| --- | --- |
| `run_id` | Our run UUID. Default: the latest run |
| `state` | `OPEN`, `CLOSED` |
| `attention` | `URGENT`, `UNSURE` |
| `outcome` | Any outcome |
| `bank` | Admin only. Officers always get their own bank |

```json
{"items": [{
  "case_id": "…", "city_case_id": "K-1", "kind": "THEFT", "state": "MONITORING", "outcome": null,
  "opened_at": "2027-01-01T23:10:00+06:00", "closed_at": null,
  "caller_bank": "BCB", "banks_involved": ["BCB", "DOEL", "NEON"],
  "amount_stolen": 85000, "amount_frozen": 50000,
  "attention": ["URGENT"], "attention_reason": "A temporary freeze ends in 8 city minutes",
  "linked_cases": 1, "llm_cost_usd": 0.0102
}], "total": 1, "limit": 20, "offset": 0}
```

- `kind`: `THEFT`, `RELEASE_REQUEST`, `ACCOUNT_REQUEST`, `OTHER`
- `state`: `INVESTIGATING`, `VERIFYING`, `ACTING`, `MONITORING`, `CLOSING`, `CLOSED`
- Default order: urgent first, then unsure, then newest

### `GET /api/cases/{case_id}`

All the fields above, plus:

```json
{
  "view": "CALLER_BANK",
  "city_now": "2027-01-01T23:24:00+06:00",
  "messages": [{"message_id": "MSG-909", "at": "…", "customer_name": "Rahima Khatun", "text": "…", "language": "BANGLISH"}],
  "summary": "The caller says 85,000 Tk left her account without permission.",
  "accounts": [{"account": "BC-2207", "bank": "BCB", "masked": false, "role": "RECEIVER", "verdict": "INVOLVED", "stolen_received": 85000, "stolen_left": 0}],
  "decisions": [{
    "decision_id": "…", "at": "…", "type": "FREEZE", "account": "NB-4471", "bank": "NEON",
    "verdict": "INVOLVED", "confidence": "HIGH",
    "reason": "85,000 Tk arrived and nearly all of it left within 4 minutes.",
    "signals": [{"name": "FAST_PASS_THROUGH", "direction": "SUSPICIOUS", "detail": "100% left in 4 minutes"}],
    "innocent_explanation": "None found that fits the records",
    "unsure_about": ["Who controls the account"],
    "documents": [{"id": "NB-C14", "title": "Circular 14: Temporary freezes"}],
    "evidence": ["TX-6048556", "ST-1"],
    "decided_by": "CODE", "corrections_used": []
  }],
  "corrections": [],
  "freezes": [],
  "message_to_caller": null, "report_to_bank": null
}
```

- `corrections_used`: one sentence for each officer correction from an earlier case that this decision took into account. Only the admin and that officer's own bank can read the officer's words.
- Every decision names the `account` and `bank` it judged. A trail bank receives only decisions about its own accounts.

- `view`: `ADMIN`, `CALLER_BANK`, `TRAIL_BANK`. It tells the page why some fields are missing.
- `role`: `VICTIM`, `RECEIVER`, `PASS_THROUGH`, `MERCHANT`, `SUBJECT`
- `verdict`: `INVOLVED`, `UNCLEAR`, `INNOCENT`. `confidence`: `HIGH`, `MEDIUM`, `LOW`
- `decided_by`: `CODE`, `CODE_AND_LLM`, `FALLBACK`

### `GET /api/cases/{case_id}/timeline?after=`

Returns every step, in order. Pass the last `seq` as `after` to get only new steps. There is no `limit`.

```json
{"items": [{
  "seq": 7, "at": "2027-01-01T23:12:00+06:00", "finished_at": "2027-01-01T23:18:00+06:00",
  "type": "ACTION", "title": "Asked Neon Bank to freeze 50,000 Tk",
  "result": "ACCEPTED, temporary", "status": "DONE", "decision_id": "…",
  "detail": {"action_type": "REQUEST_FREEZE", "basis": "NB-C14", "evidence": ["TX-6048556", "ST-1"]}
}]}
```

`type`: `MESSAGE`, `LOOKUP`, `LLM`, `DECISION`, `ACTION`, `EVIDENCE`, `RULE_CHANGE`, `ERROR`, `CLOSE`. `status`: `PENDING`, `DONE`, `FAILED`, `UNKNOWN`.

### `GET /api/cases/{case_id}/money-map`

```json
{"nodes": [{"id": "n1", "label": "BC-1029", "bank": "BCB", "role": "VICTIM", "stolen_left": 0, "frozen": 0},
           {"id": "cash", "label": "Cash", "bank": null, "role": "CASH", "stolen_left": 0, "frozen": 0}],
 "edges": [{"from": "n1", "to": "n2", "transfer": "TX-7043816", "at": "…", "amount": 85000, "stolen_part": 85000}],
 "totals": {"stolen": 85000, "frozen": 50000, "cashed_out": 35000, "at_merchants": 0, "not_frozen": 0}}
```

Node ids are made up for each answer, because the label of another bank's account is masked. `frozen` includes temporary freezes.

`frozen + cashed_out + at_merchants + not_frozen` equals `stolen`, unless some of it went back to the victim. `at_merchants` is money that reached an honest shop, which we must not freeze. `not_frozen` is still in an account and can leave.

### `GET /api/cases/{case_id}/links`

```json
{"items": [{"case_id": "…", "city_case_id": "K-4", "reason": "SAME_SUSPECT_ACCOUNT", "account": "NB-••71", "outcome": "PARTIAL"}], "hidden_count": 0}
```

An account that every case found innocent, such as an honest shop, links nothing.

`reason`: `SAME_SUSPECT_ACCOUNT`, `SAME_THEFT`. Cases this bank may not open are counted in `hidden_count`, without details.

### `GET /api/cases/{case_id}/corrections`

```json
{"items": [{"correction_id": "…", "decision_id": "…", "account": "NB-4471", "correct_verdict": "INNOCENT",
  "reason": "This shop has paid the same suppliers for years.", "created_at_real": "2027-01-01T11:40:00+06:00"}]}
```

The same list is on the case itself, so a reload still shows it. A trail bank sees only corrections about its own accounts.

### `POST /api/cases/{case_id}/corrections`

```json
{"decision_id": "…", "correct_verdict": "INNOCENT", "reason": "This shop has paid the same suppliers for years."}
```

`201` with the saved correction, in the same shape as the list. It helps in later cases about the same account, or about an account of the same bank and type with similar signals. The models weigh it there. If they stay unsure, a correction from the account's own bank about that same account decides whether to freeze. It doesn't change this case, and it never overrides a bank rule.

### `GET /api/freezes?run_id=&status=`

```json
{"items": [{"freeze_id": "FZ-1", "case_id": "…", "bank": "NEON", "account": "NB-4471", "amount": 50000,
  "kind": "TEMPORARY", "status": "ACTIVE", "basis": "NB-C14", "expires_at": "2027-01-01T23:48:00+06:00", "needs": ["POLICE_REPORT"]}],
 "total": 1, "limit": 20, "offset": 0}
```

`status`: `STARTING`, `ACTIVE`, `UNDER_REVIEW`, `LAPSED`, `RELEASED`.

## 7. Notices and documents

### Notices

```json
{"title": "Early closing on Thursday", "body": "On Thursday our branches close at 2 PM.", "starts_on": null, "ends_on": "2027-01-08"}
```

`POST` returns `201`, `PUT` returns `200`, `DELETE` returns `204`. The returned notice also has `notice_id`, `bank`, `updated_by` and `updated_at_real`.
`updated_by` is the officer's name. `GET` is paged like the other lists.

- The bank comes from the session. It is never accepted from the request.
- The AI reads notices fresh for every answer, so a change applies immediately.
- **A notice can never be the basis of a freeze.**

### Documents

`GET /api/documents?issuer=&in_force=true&q=&run_id=`

```json
{"items": [{"id": "NB-C14", "issuer": "NEON", "title": "…", "effective": "2026-12-01", "format": "TEXT", "in_force": true, "why_not": null}],
 "total": 97, "limit": 20, "offset": 0}
```

`why_not` explains an unusable document: `UNKNOWN_ISSUER`, `NOT_YET_EFFECTIVE`, `REPLACED`, `WITHDRAWN`. `/{id}` adds `body`, including text read from a scan, and `/file` returns the PDF.

## 8. What each bank can see

The **server** removes these fields; the page never receives them.

| Data | Admin | Caller's bank | Bank on the money trail | Other bank |
| --- | --- | --- | --- | --- |
| The case | Yes | Yes | Yes | `404` |
| Its own accounts and freezes | Yes | Full | Full | No |
| Another bank's accounts | Yes | Masked: `NB-••71` | Masked | No |
| Caller's name, messages, reply | Yes | Yes | No | No |
| `summary`, `report_to_bank` | Yes | Yes | No | No |
| Timeline title and detail | Yes | Yes | Only steps about its own accounts, with the caller's story removed | No |
| Decisions | All | All | Only decisions about its own accounts | No |
| Corrections | Yes | Yes | Only corrections about its own accounts | No |
| Reasons and evidence ids | All | All | Only for its own accounts | No |
| Names, phones, balances at another bank | No | No | No | No |
| LLM cost | Yes | Yes | No | No |

`summary`, `report_to_bank` and timeline text can repeat the caller's story. A bank on the money trail must not receive them.

Tests must try another bank's `case_id` directly on **every** case endpoint and expect `404`.

---

# Part B: Byte City API we call

A short guide for building `backend/app/city/`. The full reference is at `http://localhost:12027/docs` and `/API.md` while the Test Runner is running, and **it wins if this file disagrees**.

## 9. Basics

- Base URL: `{CITY_URL}/v1`. Header on every request: `Authorization: Bearer <CITY_KEY>`.
- At most **10 requests a second** per run. We aim for 8.
- Only actions take city time. Everything else answers at once.

| Method | Path | Body or result |
| --- | --- | --- |
| `GET` | `/documents?limit=&offset=&issuer=&format=` | Bank documents, up to 50 a page |
| `GET` | `/documents/{document}/file` | A document's PDF |
| `POST` | `/runs` | `{"problem", "team_url", "seconds_per_minute"}`. Test Runner only |
| `POST` | `/runs/{run}/stop` | End a run early. Test Runner only |
| `POST` | `/runs/{run}/banks/{bank}/connect` | `{"token"}` |
| `GET` | `/runs/{run}` | City time, status, messages, cases |
| `GET` | `/runs/{run}/inbox?after={n}` | Events after number `n` |
| `GET` | `/runs/{run}/documents?limit=&offset=` | Documents as they stand in this run, with `withdrawn_at` |
| `GET` | `/runs/{run}/files/{file}` | A caller's PDF |
| `GET` | `/runs/{run}/transfers/{transfer}` | One transfer |
| `GET` | `/runs/{run}/accounts/{account}` | One account. **Needed before an account check counts** |
| `GET` | `/runs/{run}/accounts/{account}/transfers?from=&to=` | Newest first, at most 200 |
| `POST` | `/runs/{run}/messages/{message}/reply` | `{"message"}`, when no case is needed |
| `POST` | `/runs/{run}/cases` | `{"message_ids": []}` returns `case_id` |
| `POST` | `/runs/{run}/cases/{case}/messages` | `{"message_id"}` |
| `POST` | `/runs/{run}/cases/{case}/actions` | Start an action, below |
| `GET` | `/runs/{run}/actions/{action}` | An action. `result` is `null` until it finishes |
| `GET` | `/runs/{run}/freezes/{freeze}` | A freeze and its status |
| `POST` | `/runs/{run}/cases/{case}/close` | `{"outcome", "message_to_caller", "report_to_bank", "evidence"}` |

At a bank that isn't connected, an account has `view: "LIMITED"`: no owner, phone or balance. Its transfers cover only tonight, with `dealt_before` in place of `other` and `memo`.

## 10. Actions

Send with an `Idempotency-Key` header. The answer is `202 {"action_id", "ready_at"}`; the result arrives later as an `ACTION_RESULT` event.

| `type` | Fields | City min | Result |
| --- | --- | ---: | --- |
| `WATCH_ACCOUNT` | `account_id`, `minutes` (5 to 30) | 1 | `account_id`, `ends_at` |
| `ASK_CALLER` | `info`, optional `message_id` | 5 | `status`, and when available `evidence_id`, `text`, `attachments` |
| `SEND_CODE` | `account_id` | 1 | `phone`, `code` |
| `REQUEST_FREEZE` | `account_id`, `amount`, `basis`, `evidence`, optional `channel: "NIGHT"` | Usually 6 | `status`, `freeze_id`, `kind`, or `reason` |
| `CONFIRM_FREEZE` | `freeze_id`, `basis`, `evidence` | 3 | `status`, or `reason` |
| `RELEASE_FREEZE` | `freeze_id`, `reason`, `evidence` | 2 | `status`, or `reason` |
| `ESCALATE` | `account_id`, `amount`, `evidence` | 8 | `APPROVED` with `evidence_id`, or `REFUSED` |
| `LIST_REQUESTS` | None | 1 | Every freeze request in this case |

- **`info`:** `TRANSACTION_ID`, `AMOUNT_AND_TIME`, `RECIPIENT`, `PAYMENT_PROOF`, `ONE_TIME_CODE`, `RECENT_ACTIVITY`, `POLICE_REPORT`, `HOW_IT_HAPPENED`, `SOURCE_OF_MONEY`
- **Caller answer `status`:** `AVAILABLE`, `LATER` (a `CALLER_UPDATE` may follow), `NONE`
- **Evidence ids:** `TX-` trace, the account's own id, `ST-` statement, `AP-` approval, `F-` file. A `MSG-` id is not evidence
- **Outcomes:** `RECOVERED`, `PARTIAL`, `LOST`, `REJECTED`, `DUPLICATE`, `RELEASED`, `RELEASE_REFUSED`
- **Rejection reasons** and what to do about them: [bank rules, section 9](bank-rules.md#9-when-a-freeze-is-refused)

The `code` from `SEND_CODE` is secret: never log it, show it in a portal, or put it in an LLM prompt. Code compares it with the caller's answer.

## 11. Events we receive

| `kind` | Other fields |
| --- | --- |
| `BANK_JOINED` | `bank`, `name`, `token` |
| `RUN_STARTED` | `starts_at`, `ends_at`, `seconds_per_minute` |
| `MESSAGE` | `id`, `bank`, `customer`, `text`, `transfer_ref`, `attachments` |
| `ACTION_RESULT` | `action_id`, `result` |
| `CALLER_UPDATE` | `message_id`, `info`, `evidence_id`, `text`, `attachments` |
| `TRANSFER_SEEN` | `action_id`, `account_id`, `transfer` |
| `FREEZE_LAPSED` | `freeze_id`, `account_id`, `amount` |
| `RULE_CHANGE` | `bank`, `withdrawn`, `document`, `freezes_under_review` |
| `RUN_ENDED` | None |
| `CONNECTION_CHECK` | None. `run_id` is `R-0`, `n` is `0` |

## 12. Errors our client must handle

| Status | `error` | What we do |
| ---: | --- | --- |
| 400 | Any | Our bug. Record it, don't retry |
| 401 | `MISSING_KEY`, `WRONG_KEY` | Stop and alert: `CITY_KEY` is wrong |
| 403 | `TOKEN_INVALID` | Check that the token belongs to this run |
| 403 | `BANK_NOT_CONNECTED` | Work with limited records. Freezes are still allowed |
| 404 | `*_NOT_FOUND` | Treat as a fact: for example, the claimed transfer doesn't exist |
| 409 | `RUN_NOT_STARTED` | Connect the remaining banks, then wait |
| 409 | `RUN_FINISHED` | Stop acting in that run |
| 409 | `CASE_CLOSED` | Don't retry. A closed case accepts actions only while one of its freezes is under review |
| 409 | `MESSAGE_IN_CASE` | Use the `case_id` in the error |
| 409 | `KEY_REUSED` | Our bug: one key was used for two different requests |
| 429 | `SLOW_DOWN` | Wait, then retry |
| 503 | `BANK_UNAVAILABLE` | It did not happen. Retry with the same key |
| 504 | `BANK_TIMEOUT` | **It may have worked.** For a freeze, use `LIST_REQUESTS` before retrying |
