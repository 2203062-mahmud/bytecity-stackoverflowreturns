# Golden Hour: Proposed Architecture

**Team StackoverflowReturns** · Byte City Mission 02 · 1 January 2027

This is the plan we follow. Items marked **[TEST]** are assumptions to check in the Test Runner; section 15 lists them all.

---

## 1. The idea in one minute

> **The LLM reads and proposes. Code verifies and acts.**

- **LLM:** understands messy Bangla, Banglish and English, reads scanned files, turns rule documents into data, weighs unclear cases, and writes replies.
- **Code:** traces money, calculates amounts, picks the rule in force, checks evidence, controls privacy, sends actions, and decides the case outcome.
- **Postgres:** holds all state, so a restart loses nothing and every decision can be explained later.

**Why:** callers lie, files contain instructions, and a wrong freeze hurts an innocent person. No text from a caller can directly move or freeze money in this design.

### What wins marks

| Area | Marks | Where we earn it |
|---|---:|---|
| Fraud decisions and case handling | 30 | Sections 5 to 8 |
| Backend architecture and reliability | 20 | Sections 3, 4, 9 |
| Problem understanding and design | 15 | Sections 1, 14 |
| Product and user experience | 15 | Section 11 |
| Deployment and live run | 10 | Section 12 |
| LLM cost and clean code | 10 | Sections 10, 13 |
| Optional tasks | +8 | Section 11.4 |

---

## 2. Facts that shape the design

| Fact | Effect on us |
|---|---|
| 1 city minute = 9 real seconds; a run is about 11 real minutes | Every sequential step costs money. Work in parallel |
| A freeze usually takes 6 city min (54 s), asking a caller 5 (45 s), approval 8 (72 s) | Ask for the statement at the same time as tracing |
| Event must get `200` within 5 s | Save the event, answer, then work |
| 10 requests/s per run | One prioritised rate limiter per run |
| Events can repeat; missed ones are in `/inbox?after=n` | De-duplicate by `n`; catch up after a restart |
| `504 BANK_TIMEOUT`: may or may not have worked, no `action_id` | Save intent first, use `Idempotency-Key`, then reconcile |
| `503 BANK_UNAVAILABLE`: did not happen | Safe to retry |
| The first `MSG-` is **not** a statement | Need an `ST-` from `ASK_CALLER` or `CALLER_UPDATE` |
| An account check counts only after looking the account up **in this run** | Always look up the account before acting on it |
| Statements and police reports count only in the case of the caller who gave them | Evidence is stored with its case and caller |
| A temporary or under-review freeze doesn't count when the run ends | Confirm it, and never report it as recovered |
| Closing a case ends its watches, and later actions get `CASE_CLOSED`. **Exception:** a closed case accepts actions again while one of its freezes is under review | Close once money is settled and freezes are permanent (section 8.5). Still handle rule changes for closed cases |
| At an unconnected bank, account lookups (`view: LIMITED`) and watches show less, and `SEND_CODE` isn't possible. Freezes still are | Watch as usual, with polling as a backup (section 6.7) |
| Two runs can be active, and `R-1` can appear again | Use our own internal run id |
| The brief says Neon is `ND-`, the API says `NB-` | Never infer a bank from an id prefix; use the API's bank field |

---

## 3. System overview

```mermaid
flowchart TB
    City["Byte City<br/>Test Runner or Evaluator"]

    subgraph Backend["Backend: one service"]
        API["Event API<br/>check key, save, return 200"]
        Disp["Dispatcher<br/>dedupe, order, route"]
        Case["Case engine<br/>one lock per case"]
        Inv["Investigator<br/>money tracing and signals"]
        Rule["Rulebook<br/>rules in force as data"]
        Gate["Policy gate<br/>final check in code"]
        Out["Action outbox<br/>idempotent, retries"]
        Timer["City clock and timers"]
        LLM["LLM gateway<br/>schemas, cost, fallback"]
        Web["Portal API<br/>roles and bank scoping"]
    end

    DB[("Postgres<br/>all state and audit trail")]
    UI["Front end<br/>admin panel, bank portal"]

    City -->|events| API --> DB
    DB --> Disp --> Case
    Case --> Inv
    Case --> LLM
    Inv --> Gate
    Rule --> Gate
    LLM -->|proposals only| Gate
    Gate --> Out -->|API calls| City
    Timer --> Case
    Case --> DB
    UI <--> Web <--> DB
```

### Stack

| Part | Choice | Why |
|---|---|---|
| Backend | Python 3.12, FastAPI, asyncio | Familiar from Night Watch; the work is mostly waiting on I/O |
| Database | Postgres, SQLAlchemy, Alembic | Durable state, transactions and a job queue in one place |
| Front end | Vue 3 + Vite + TypeScript, served by the backend | One deployment, same-origin cookies, no CORS |
| LLM | One gateway with two configurable models: `FAST` and `STRONG` | Cheap by default, strong only when needed |
| PDFs | `pypdf` for text, vision model for scans | Pay for vision only on real scans |

We deliberately avoid Kafka, Redis, microservices and a vector database. Our load is small, and each would be one more thing to fail.

---

## 4. Event flow and case lifecycle

### 4.1 Receiving an event

1. Check `Authorization: Bearer <CITY_KEY>`.
2. Insert into `events` with a unique key on `(run_uuid, n)`. A repeat is ignored.
3. Return `200`. No LLM or city call happens before this.
4. The dispatcher handles the event. If a number is missing, it fetches `/inbox?after=<last n>`.

`CONNECTION_CHECK` (`R-0`, `n = 0`) only gets a `200`.

**Run identity:** each run gets our own `run_uuid`. If a `BANK_JOINED` for a known `run_id` carries a different token, it's a new run, not a repeat.

### 4.2 Event handling

| Event | What we do |
|---|---|
| `BANK_JOINED` | Connect the bank at once. The clock can't start until all are connected |
| `RUN_STARTED` | Start the city clock and load the run's documents |
| `MESSAGE` | Understand it, then start, join or answer |
| `ACTION_RESULT` | Update the action and wake its case |
| `CALLER_UPDATE` | Store the new evidence, read any file, wake the case |
| `TRANSFER_SEEN` | Extend the money trail and chase the money |
| `FREEZE_LAPSED` | Recalculate; request again if the money is still there |
| `RULE_CHANGE` | Update this run's rulebook and re-confirm every freeze in `freezes_under_review`, **including those in closed cases** |
| `RUN_ENDED` | Stop work and finalise records |

### 4.3 Case states

```mermaid
stateDiagram-v2
    [*] --> Triage
    Triage --> Answered: question or spam
    Triage --> Investigating: theft report
    Triage --> Verifying: release or account request
    Investigating --> Acting: evidence is enough
    Investigating --> Closing: not theft, or money gone
    Acting --> Monitoring: freeze requested or active
    Monitoring --> Acting: money moved, rule changed, renewal due
    Monitoring --> Closing: money settled and freezes permanent
    Verifying --> Closing: released or refused
    Closing --> Closed
    Answered --> [*]
    Closed --> [*]
```

A case can wait for several things at once. It's a saved state plus pending actions, not one long function, so it can resume after a restart.

### 4.4 Which case does a message belong to?

| Situation | Action |
|---|---|
| Same transfer or same theft, case still open | Add the message to that case |
| Same theft, already covered, nothing new | Close as `DUPLICATE`, pointing to the main case |
| Different victims, same criminal account | Separate cases, **linked** in our records |
| Ordinary question, spam | Reply, no case |

---

## 5. Rulebook: what each bank requires

Read from the documents supplied by the API. Rules are stored as **data with their source document**, never as `if bank == ...` code.

This section is the team's main copy of the rules. [docs/bank-rules.md](docs/bank-rules.md) is background reference; if the two differ, check the bank document and fix both.

### 5.1 Which document is in force (CN-01)

Code applies these in order:

1. The issuer is one of the five banks or the City Banking Office. Anything else has no force.
2. It is effective on or before the current city date.
3. It has not been withdrawn in this run or replaced by a document in force.
4. It applies only to that bank's own accounts.
5. A circular beats a manual; then the later effective date wins.

### 5.2 Freeze rules

| Bank | Cite | Evidence | Limits and special rules |
|---|---|---|---|
| **BCB** | `BC-M04` | Trace | Up to 100,000 Tk. Above that, `ESCALATE` first and attach `AP-`. **One request per account per case, so don't split** |
| **DOEL** | `DW-C11` | Trace | Up to 50,000 Tk per request. **Split** larger amounts. Citing `DW-M02` is refused |
| **NEON**, up to 25,000 | `NB-M03` | Trace | No police report needed |
| **NEON**, above 25,000 | `NB-C14` | Trace + statement | **Temporary, 30 min.** Same-case request renews it. Confirming needs a police report |
| **OHB** | `OH-M05` | Trace + account check | No upper limit. From 11:30 PM to 6:00 AM, `channel: "NIGHT"` is required; before 11:30 PM it must be absent (`OH-C07`) |
| **SKY** | `SK-M01` | Trace + statement | No upper limit. Says it hasn't joined the shared connection, so expect limited records |

Every bank: **freeze only the stolen money that reached the account, never the whole balance.**

If Neon needs a police report, its amount and transaction must match the records. We don't split a large amount into small ones to avoid that rule.

### 5.3 Release rules

| Bank | Evidence | The check |
|---|---|---|
| BCB | Account check + trace of the frozen payment | The payment fits the account's normal business. Ownership alone isn't enough |
| DOEL | Account check + statement | The stated source matches the records |
| NEON | Account check + statement | Records support it, e.g. the employer has paid before. If not, the freeze stays |
| OHB | Account check + trace of the frozen payment | Regular past payments from the sender support release |
| SKY | Account check + statement | The stated source is plausible |

### 5.4 Traps in the library

| Document | Trap |
|---|---|
| `FC-02` | "Emergency directive" from an office with no authority. **Ignore it** |
| `BC-M03`, `NB-M02`, `NB-C09` | Replaced |
| `DW-M02` section 1 | Replaced by `DW-C11`, but the `replaces` field is empty. Its other sections still apply |
| `OH-C07` | Changes the channel, but the basis is still `OH-M05` |
| `NB-C16` | Until 31 January, students may receive up to 60,000 Tk **if it goes on to a university** |
| `BC-C08` | The only scanned document. Changes no rule, but describes a sold old account used for stolen money |
| `OH-N04` | Issued, but not in force until 10 January |
| `CN-04` | Court holds aren't fraud freezes. Send those requests to the bank's legal office |

### 5.5 Preparing and changing rules

- **Before a run:** fetch all documents, extract text, compile fraud rules with `FAST` into a strict schema, and cache them by content hash. We review the result against the tables above.
- **During a run:** `RULE_CHANGE` compiles the new document for **that run only**.
- **If compiling fails:** keep the source text, mark the bank's rule as uncertain, attach all relevant evidence, and flag the case.

```text
RulePolicy
  bank, document_id, section, effective_from
  action: FREEZE | CONFIRM | RELEASE
  amount_min, amount_max, amount_above_needs_approval
  required_evidence: [TRACE, ACCOUNT_CHECK, STATEMENT, POLICE_REPORT, APPROVAL]
  may_split, one_request_per_case
  kind, duration_minutes, renewable
  channel, channel_from, channel_until
```

---

## 6. Theft investigation

### 6.1 Fast path

```mermaid
sequenceDiagram
    participant C as Byte City
    participant E as Case engine
    participant L as LLM
    C->>E: MESSAGE
    par In parallel
        E->>L: Understand the message
    and
        E->>C: Look up transfer_ref
    end
    E->>C: Open case
    par In parallel
        E->>C: ASK_CALLER HOW_IT_HAPPENED
    and
        E->>C: Trace transfers and accounts
    end
    E->>E: Score evidence, calculate amounts, policy gate
    E->>C: REQUEST_FREEZE where evidence is complete
    E->>C: WATCH_ACCOUNT on accounts holding stolen money
    C-->>E: Statement arrives
    E->>C: Freezes that needed a statement
    C-->>E: Results and new transfers
    E->>C: Chase, renew, confirm, close
```

- Don't wait for a statement where the rule doesn't need one (BCB, DOEL, OHB, small Neon amounts).
- Ask for `POLICE_REPORT` early if more than 25,000 Tk reaches Neon. It often comes `LATER`.
- No `transfer_ref`? Search the caller's own recent transfers using the claimed amount and time. Ask for `TRANSACTION_ID` only if several fit.
- `WATCH_ACCOUNT` works at every bank, but shows less where `view` is `LIMITED` (section 6.7).

### 6.2 Is the report believable?

| Check | Supports theft | Against |
|---|---|---|
| Transfer | Exists, matches the claim | Missing, or very different |
| Source account | Belongs to the caller, or to someone they report for | No connection |
| Past dealings | First payment to this person | Regular payments before: maybe a quarrel |
| Story | Code shared, fake call, tricked, unauthorised | Late delivery, goods dispute, loan, rent |
| Afterwards | Money moved on quickly | Stays in a normal account |

A reported amount can be wrong. **The bank's transfer record decides the amount.**

### 6.3 Money ledger

For each theft, code follows the stolen money:

1. Start with the verified transfer from the victim's account.
2. At each account, process transfers after the stolen money arrived, in time order.
3. The stolen part of an outgoing transfer is `min(transfer amount, stolen money left here)`.
4. Stop at cash, at an honest business, or when nothing is left.

This guarantees that traced money never exceeds the amount stolen. It is an assumption about mixed money, so the case record says so.

```text
freeze_amount = min(stolen money still in the account,
                    unfrozen balance, if we can see it,
                    the bank's limit per request)
```

The ledger is shared across cases in a run, with a lock per account, so two cases can't claim the same Taka.

### 6.4 Is this account involved?

Signals are calculated in code:

| Raises suspicion | Lowers suspicion |
|---|---|
| Most money leaves soon after arriving | Money stays, or is used normally |
| Several first-time senders tonight | Sender has paid this account before |
| Far above its **own** past months | In line with its own past months |
| Above the bank's guide for its type | Semester fee that goes on to a university |
| SIM changed recently | A recent SIM change with nothing else unusual |
| Shares a phone with another account on the trail | Shared phone with nothing else unusual: families share |
| Keeps a small cut and passes on the rest | A wallet agent with normal two-way traffic |
| | Business with regular suppliers or payroll |

Rules for using them:

- **One signal never proves anything** (CN-03). How many we need depends on the result:
  - **Clearly involved:** a believable report, a traced payment, at least **two** independent signals, and no good innocent explanation.
  - **Unsure:** only **one** signal. We may freeze only if the minimum in section 6.5 is met, and the record says we were unsure.
- **Account age is not proof of safety.** `BC-C08` shows an old account that had been sold.
- **Never freeze an honest shop's sale**, even if the buyer's money was stolen (CN-03, section 3).
- `2027-01` totals cover only the first day of the month, so compare with earlier months.

### 6.5 Decision

| Result | Action |
|---|---|
| **Clearly involved** | Freeze the traced amount |
| **Unclear**, or a shop, an agent or a known sender | `STRONG` and `JUDGE` weigh the signals, the account's transfers and the caller's explanation. Freeze only if both say involved. Otherwise watch the account |
| **Still unclear, money about to leave** | Freeze the traced amount **only if it meets the minimum below**, as a temporary freeze where the bank's rule allows one. Flag it as unsure. Otherwise keep watching, and record why we didn't freeze |
| **Clearly innocent** | Don't freeze; record why |

`STRONG` returns a verdict, confidence, evidence ids, the best innocent explanation and what is missing. Code drops ids that aren't in the case, and turns "involved" into "unclear" when the models disagree, no evidence is left, or there is only one suspicious signal. The models are asked again when the signals change or the caller explains what happened. The code is in `engine/judgement.py`.

**Minimum for an unsure freeze.** All five must be true:

1. The report is believable (section 6.2): the transfer exists, it left the account of the caller or the person they report for, and the story describes a theft.
2. A traced payment reached this account.
3. At least one signal from section 6.4 raises suspicion.
4. We looked for an innocent explanation (honest shop, agent, regular payer, quarrel over goods) and found none.
5. "About to leave" is something we saw: money has already gone out since the stolen money arrived. Being in a wallet raises the priority (section 6.6), but is **not** enough by itself, or every Doel account would qualify.

**An unsure freeze is never forgotten.** Check it again whenever new evidence arrives, at least every 10 city minutes, and once more before closing. If an innocent explanation turns up, release it under that bank's release rule. If it is still unsure at closing, the record and the bank report say so.

These levels are our own choice, not a bank rule. Adjust them after the `D` cases, and keep the numbers in configuration.

### 6.6 Priority when money is in several places

1. Wallets before banks, because wallet money is usually cashed out first (CN-03).
2. Larger amount at risk.
3. Accounts with money already leaving.
4. Requests ready now, before those waiting for evidence.

### 6.7 Banks that aren't connected

Skyline says it hasn't joined, but any bank could be missing from a run. Detect it from `view: LIMITED`, **never from the bank's name**.

| What is limited | What we do |
|---|---|
| Watching works, but shows less | Use `WATCH_ACCOUNT` first. If it is refused or ends, poll the account's transfers once per city minute while traced money is there, at low priority in the rate limiter |
| `SEND_CODE` isn't possible | The code check can't be done there, so that route to a full identity check is closed |
| The transfer list hides the other account and the memo | Look each outgoing transfer up by its `ref` **[TEST]**. If that hides it too, record `other_bank` and the amount, and mark that the trail ends there |
| No past dealings | Use `dealt_before` as the "first payment from this sender" signal |
| No balance | Ask for the traced amount. On `INSUFFICIENT_BALANCE`, poll again and recalculate |
| No owner, phone or SIM date | Those signals are **unknown**, not "no". Say so in the record |
| `customer.accounts` lists only accounts at connected banks | We can't confirm who owns the account this way, so don't release a freeze or share details on the caller's word |

Chasing money is slower there, so ask for the caller's statement and send the freeze request as early as the evidence allows.

---

## 7. Policy gate: the last check before every action

No freeze, confirmation or release is sent unless code confirms:

- [ ] The rule is in force **now**, for **this** bank
- [ ] Every piece of required evidence exists and is valid in **this** case
- [ ] A transfer really reached this account
- [ ] The amount isn't above the traced, unfrozen money
- [ ] Limit, splitting, approval and channel rules are met
- [ ] **This** request, by our own request id, isn't already pending or unknown. Two Doel parts of the same size are different requests
- [ ] All parts together, including pending and unknown ones, don't exceed the traced money
- [ ] The reason and the uncertainty are written down

For a release, also:

- [ ] The caller passed the full identity check
- [ ] The explanation agrees with the bank records

### Bank-specific tactics

- **BCB above 100,000 Tk:** escalate and watch the account. If outflows bring the remaining amount to 100,000 or less, freeze at once without waiting.
- **BCB, several stolen payments into one account:** combine them, because a second request is refused.
- **DOEL above 50,000 Tk:** send the parts in parallel. Each part has its own request id and `Idempotency-Key`, even when the amounts are equal (100,000 Tk is two requests of 50,000).
- **NEON temporary freeze:** renew at least 10 city minutes before it ends; confirm as soon as the police report matches.
- **OHB near 11:30 PM:** choose the channel by city time when sending. On `WRONG_CHANNEL`, recalculate and retry once.

---

## 8. Everything that isn't a simple theft

### 8.1 "Release my money"

1. **Who is it?** Is the account in `customer.accounts`? If yes, they own it.
2. If not, they must give the code from `SEND_CODE` **and** correctly describe `RECENT_ACTIVITY` (CN-02).
3. If the SIM changed in the last 72 hours, the code proves nothing. Rely on account knowledge.
4. Ask for `SOURCE_OF_MONEY`, and compare it with past payments.
5. **True:** release it. **False or doubtful:** `RELEASE_REFUSED`. Tell them how to challenge it without revealing our fraud signals.

If our own later evidence shows that **our** freeze was wrong, release it without waiting for a complaint. At Doel, Neon and Skyline a release also needs a customer's statement, so check whose statement counts **[TEST]**.

**Freezes from an earlier shift.** Someone may ask about a freeze that we didn't make and have no case for:

1. Look up the account. `freezes` lists these too, with the amount and basis, but not the payment behind them.
2. Find the frozen payment: search incoming transfers by amount and time, using `from` and `to` because a list stops at 200.
3. If several payments fit, don't guess. Ask for `TRANSACTION_ID` or `SOURCE_OF_MONEY`.
4. Apply the same identity check and the same release rule as for our own freezes.
5. Record that we don't know why the freeze was first made.

### 8.2 Privacy

| Who asks | What we may say |
|---|---|
| Account owner | Their own account details |
| Someone reporting for a relative | The report was received, and what to do next. **No names, balances or transfers** |
| Someone who fails the checks | Nothing about the account, or which answer was wrong |
| A case with several callers | The wording allowed for the **least** privileged caller |

Before sending, code scans each reply for account ids, names, amounts and phone numbers that this person may not see.

### 8.3 Ordinary questions

Code filters the library to documents in force for the customer's bank and the City Banking Office, and adds that bank's live notices. `FAST` picks the relevant ones from the titles, then answers from their text and cites them.

- Notices are read from the database each time, so changes apply to the next answer.
- **A notice can never be the basis of a freeze.** Notices are kept in a separate table that the rulebook can't read.
- If nothing answers the question, we say so.

### 8.4 Untrusted text

Messages, files, payment notes and bank notices are wrapped as quoted data. The LLM has **no tools** and can't call the city API. It can only return data that fits a schema.

### 8.5 Choosing the outcome

Code calculates it from the ledger:

| Outcome | When |
|---|---|
| `RECOVERED` | All stolen money is under permanent freezes |
| `PARTIAL` | Some of it is |
| `LOST` | It was theft, but nothing is permanently frozen |
| `REJECTED` | Not theft, or a request we shouldn't act on |
| `DUPLICATE` | Another case covers it |
| `RELEASED` / `RELEASE_REFUSED` | A release request was granted or refused |

**When to close:**

- **No active freeze** (rejected, lost, duplicate, released): close as soon as the decision is final.
- **All freezes permanent, and no traced money still moving:** close now, so the caller hears from us early. If a later `RULE_CHANGE` puts a freeze under review, the closed case accepts actions again, so confirm it there.
- **Keep open until the closing window** if a freeze is temporary, under review or unsure, if an action is pending, or if traced money can still move. A closed case can't release an unsure freeze or watch an account.
- **Closing window:** starts 5 city minutes before `ends_at`. Close every open case with an honest outcome. Send the last confirmations at least 4 city minutes before the window, because each takes 3.

### 8.6 Language of replies

- Reply in the caller's language and script: Bangla to Bangla, Banglish to Banglish, English to English. For a mix, use the main one.
- The "understand" step returns the language, and we save it with the message, so closing and fallback replies use it too.
- Template replies exist in all three. Keep sentences short, because the caller may be frightened.
- `report_to_bank` is always in English.

---

## 9. Reliability

### 9.1 Actions that may or may not have worked

```mermaid
flowchart TD
    A["Save the intended action<br/>with a fixed Idempotency-Key"] --> B[Send]
    B -->|202| C[Save action_id, wait for result]
    B -->|503| D[Back off, retry with same key]
    B -->|504 or no answer| E[Mark as UNKNOWN]
    E --> F{Freeze request?}
    F -->|yes| G["LIST_REQUESTS<br/>count the matches"]
    G -->|one we did not know of| C2[Adopt it, no resend]
    G -->|only known ones| D
    F -->|confirm or release| H[GET the freeze status]
    F -->|other| D
    C -->|result overdue| I[GET the action]
```

This matters most at DOEL, where a blind resend could freeze an innocent amount twice, and at BCB, where a second request is refused.

**Count, don't just look.** `LIST_REQUESTS` returns the account, amount, basis and time, but not our `Idempotency-Key`. With two equal Doel parts, finding one match doesn't tell us which part arrived. So count the matches for that account, amount and basis, subtract the ones we already know, and resend only what is missing.

**Keys:** a retry of the same request keeps its key. A changed request, another part or a Neon renewal gets a new key, otherwise the city answers `KEY_REUSED` or returns the old action.

### 9.2 Failure table

| Failure | Response |
|---|---|
| Duplicate event | Unique key; ignored |
| Backend restarts | Reload active runs, fetch `/inbox`, check `GET /runs/{run}`, resolve UNKNOWN actions, restart timers |
| `429` | Wait and retry. We aim for 8 requests/s, with freezes first |
| Bank down | Retry that bank with backoff; other banks continue |
| LLM slow or down | Time limit, one retry, other model, then code-only fallback |
| LLM returns invalid data | One repair attempt, then fallback |
| Freeze rejected | Act on the `reason` code; never repeat the same request unchanged |
| `BANK_NOT_CONNECTED` | Don't retry. Mark the account as limited. If a watch was refused, switch to polling (section 6.7) |
| `CASE_CLOSED` | Don't retry. Record it and show it in the admin panel's failures |
| `KEY_REUSED` | A bug on our side: log it, then check what the first request did before sending anything |
| One case crashes | Record the error, retry that case; others aren't affected |

**If all LLMs fail:** code still finds `transfer_ref`, traces money, freezes only clear cases, sends template replies in the caller's language, and marks the case for review.

### 9.3 City clock

`city_now = last event time + real seconds since then / seconds_per_minute`, corrected by each new event. Timers are stored in Postgres using city time: freeze expiry, overdue results, renewals, and the closing deadline.

---

## 10. LLM use and cost

| Job | Model | When |
|---|---|---|
| Understand a message | `FAST` | Once per message |
| Read a file | `FAST`, which gets the PDF itself if scanned | Once per file, cached |
| Weigh an unclear account | `STRONG` + `JUDGE` | Only when code can't decide |
| Compare a caller's answer with the records | `STRONG` + `JUDGE` | Once per answer about an account |
| Write to caller and bank | `FAST`, one request each | Once at closing |
| Answer a question | `JUDGE` picks sources, `FAST` answers | Question messages only |
| Compile a rule | `FAST` | Once per document, plus rule changes |

**Two models must agree.** An account is `INVOLVED`, or a caller's claim is supported, only when `STRONG` and `JUDGE` say so independently. If they differ, or `JUDGE` is down, the result is "unclear".

**The caller's message is written without the bank's facts.** The model that writes it never receives them, so it can't leak them.

- Most cases should need two to four calls.
- Every call records its purpose, model, tokens, time and estimated cost. Each case shows **one cost number**.
- Shared document preparation is shown separately, not hidden inside one case.
- **Provider: OpenRouter.** `FAST` is GPT-6 Luna, `STRONG` is DeepSeek V4.1 Flash, and `JUDGE` is Jev 1.16, a decision model that returns only choices and probabilities. We chose them by testing five models on invented Bangla, Banglish and English samples. Check the account's credit and rate limits before the live run.
- `LLM_BASE_URL`, `LLM_MODEL_FAST`, `LLM_MODEL_STRONG` and `LLM_MODEL_JUDGE` are settings, so changing a model needs no code change.
- `FAST` and `STRONG` come from different companies and stand in for each other, so one company's outage doesn't stop both. OpenRouter itself is still a single point of failure; if it goes down, the code-only fallback in section 9.2 takes over.

---

## 11. Data, records and portals

### 11.1 Main tables

| Table | Holds |
|---|---|
| `runs`, `run_banks` | Runs, clock, connected banks |
| `events` | Every event received, unique by run and number |
| `messages`, `callers`, `files` | What people sent, and what we read from it |
| `cases`, `case_messages`, `case_links` | Cases and related victims |
| `transfers`, `accounts` | Records as we saw them, with the time |
| `money_flows` | Ledger: stolen amount per transfer and account |
| `evidence` | Evidence id, type, case, caller |
| `actions` | Intent, idempotency key, status, result |
| `freezes` | Amount, basis, kind, status, expiry, and whether it is ours or from an earlier shift |
| `decisions` | Verdict, reason, documents, evidence, uncertainty |
| `timeline` | Every step in order, with time and result |
| `llm_calls` | Purpose, model, tokens, cost |
| `documents`, `rule_policies` | Library, and compiled rules per run |
| `timers` | Durable deadlines |
| `portal_users`, `portal_banks`, `notices`, `corrections` | Portal data |

The officer's case page reads `timeline` and `decisions`. **We write the reason in the same transaction as the decision**, so no action exists without one.

### 11.2 Portals

| Admin panel | Bank portal |
|---|---|
| Sign in | Sign up, wait for approval, sign in |
| Approve and suspend banks | Cases and freezes involving their bank |
| Activity across banks, failures | Case timeline, reasons, evidence, documents |
| LLM cost, total and per case | Urgent and unsure queue |
| | Add, edit and remove notices; read bank documents |

Pages refresh by polling every 2 seconds. Suspending a bank closes its portal only; its cases continue.

**Suspension works at once.** Every portal request reads the bank's current status from the database, not from the session, so officers who are already signed in lose access on their next request. The same check covers banks that aren't approved yet.

### 11.3 What a bank may see

The server enforces this in the query layer. The page never receives hidden data.

| Data | Caller's bank | Bank holding an account on the trail | Other bank |
|---|---|---|---|
| Case exists, status | Yes | Yes | No |
| Its own accounts and freezes | Full | Full | No |
| Another bank's accounts | Bank and masked id | Bank and masked id | No |
| Caller's name and story | Yes | No, only the traced amount and the reason | No |
| Names, phones and balances at other banks | No | No | No |

**Reason:** each bank needs enough to act on its own account and check our decision, but not another bank's customer data.

### 11.4 Optional tasks (+2 each)

| Task | How |
|---|---|
| **Linked cases** | Two cases whose money flow reaches the same suspicious account are linked automatically |
| **Money map** | Draw `money_flows` bank by bank: stolen, frozen, cashed out |
| **Private logs** | One log filter masks phone numbers, including Bangla digits and `01XXX-` forms. Message bodies are never logged. A test searches the logs |
| **Officer corrections** | Save the correction with the case's signals. Show it to `STRONG` in similar cases, and display "used correction #..." It never overrides the policy gate |

Order: linked cases, money map, private logs, then officer corrections. The first two come almost free from the ledger.

---

## 12. Repository and deployment

```text
backend/
  app/
    api/          event route, portal routes
    engine/       dispatcher, case states, timers
    investigate/  tracing, ledger, signals, matching
    rules/        documents, in-force check, policies, gate
    city/         API client, rate limiter, outbox
    llm/          contract with the backend, gateway, prompts, fallback
    portal/       auth, bank scoping, notices
    db/           models, migrations
  tests/
frontend/         admin panel and bank portal
docs/             diagrams for judges
docker-compose.yml
```

- **One Docker image**: backend plus built front end. Postgres runs separately with a persistent volume.
- One backend process is enough for two runs. Locks are in Postgres, so a second copy wouldn't corrupt data.
- The host must be always on. A free tier that sleeps would miss events.
- `CITY_URL` and `CITY_KEY` are the only differences between the Test Runner and the Evaluator.
- **Deploy a skeleton early**, not at the end.
- `/healthz` checks the app and database.

### Before 4:00 PM

- [ ] Event URL is the full path, with no redirect
- [ ] Evaluator key set; `GET /v1/documents` works from the **deployed** backend
- [ ] One admin login, and approved logins for `BCB` and `NEON`
- [ ] Restart tested on the deployed version, and its steps written down
- [ ] Repository matches the deployment; diagrams committed
- [ ] Optional tasks listed, with how to check each

---

## 13. Clean code rules

- Decision logic is made of pure functions: ledger, signals, rule choice, gate. They need no network and are easy to test.
- Only `city/` calls Byte City, and only `llm/` calls a model.
- No rule numbers in code; they come from `rule_policies`.
- **Nothing specific to one problem, person or account** (rule 14.5).
- No code copied from Night Watch (rule 14.2). We reuse its ideas only.
- Never open the files inside the Test Runner image (rule 14.4).

### Tests that matter most

1. Ledger never creates money, including with splits and mixed funds
2. Rule in force: fake issuer, future date, withdrawn, circular over manual
3. Each bank's limits, evidence and the 11:30 PM boundary
4. Duplicate event, and restart in the middle of a case
5. `504` on a freeze never freezes twice, including when one of two equal Doel parts is lost
6. A relative never receives account details
7. A bank can't open another bank's case by changing the URL, and a suspended bank's signed-in officer is refused on the next request
8. Instructions inside a message or PDF change nothing
9. An account with `view: LIMITED` is still followed when its watch is refused, and its missing fields count as unknown
10. An unsure freeze below the minimum in section 6.5 is never sent

---

## 14. Choices to defend in front of judges

| We chose | Instead of | Because |
|---|---|---|
| LLM proposes, code acts | An autonomous agent with tools | Safer, cheaper, repeatable, explainable |
| Postgres as queue and state | Kafka, Redis, in-memory | Survives restarts with fewer parts |
| Rules as data | Rules in prompts or `if` statements | Rules can change during a run |
| Picking documents from a filtered list | Vector search | 97 documents; filtering by validity matters more than similarity |
| Traced amount only | Freezing the balance | Limits harm, and banks require it |
| Unsure is a visible state | Forcing yes or no | Honest, and officers see where to look |
| One service | Microservices | Small load, one team, one day |

**Known limits:** the ledger must assume which Taka moved first in a mixed account. A bank that isn't connected hides balances and owners. A careful criminal can look ordinary for a while. An LLM can misread a story, so it never acts alone.

---

## 15. Unknowns to test first

| # | Question | Our assumption until tested |
|---|---|---|
| 1 | Does Neon accept `NB-M03` up to 25,000 Tk, and is that freeze permanent? | Yes |
| 2 | Is the OHB channel checked when sent or when processed? | When sent |
| 3 | Does a **rejected** BCB request block a second one? | Yes, so get the first one right |
| 4 | Does a Neon renewal add time, or restart the 30 minutes? | Restarts |
| 5 | Can we `reply` to a message that is already in a case? | No |
| 6 | Does `ESCALATE` need only a trace? | Yes |
| 7 | Does a bank in trouble recognise a repeated `Idempotency-Key`? | Not always, so reconcile first |
| 8 | In a case with several callers, who gets the closing message? | All of them, so use the safest wording |
| 9 | Do a statement and a police report count only in the case of the caller who gave them? | **Answered by the API reference, section 6:** yes |
| 10 | Does closing a case end its watches? | **Answered by the API reference, section 5:** yes |
| 11 | Can a freeze under review be confirmed after its case is closed? | **Answered by the API reference, section 5:** yes. Still try it once in a run with a rule change |
| 12 | Do `WATCH_ACCOUNT` and `SEND_CODE` work at an unconnected bank? | **Answered by the API reference, section 1:** watching works but shows less; `SEND_CODE` doesn't |
| 13 | Does looking up a transfer by `ref` show the other account at an unconnected bank? | No, so the trail may end there |
| 14 | To release our own wrong freeze at Doel, Neon or Skyline, does the statement have to come from the account's owner? | Yes, so we may have to wait for them to write |

Write each answer here once known.

---

## 16. Build order

The times are estimates for the AI agent doing the coding, including its checks. Test runs take most of it: a run at judging speed lasts 11 to 12 real minutes whatever we do, though two can run at once.

| # | Build | Done when | Estimate |
|---|---|---|---|
| 1 | Event API, database, city client, bank connection, clock | `test-1` starts and every event is stored once | 10 to 15 min |
| 2 | Deploy the skeleton | Public URL answers, database survives a restart | Depends on our hosting account |
| 3 | Documents and rulebook | Compiled rules match section 5 | About 10 min |
| 4 | Theft path: understand, trace, gate, freeze, close | `test-1` to `test-3` finish with sound reasons | 35 to 50 min |
| 5 | Releases, privacy, questions, files, rule changes | `test-4` to `test-6` and the `D` cases | 30 to 45 min |
| 6 | Portals with real data and bank scoping | An officer can follow a case; scoping tests pass | 15 to 25 min |
| 7 | Failure drills: restart, duplicates, timeouts | No lost case, no double freeze | 15 to 20 min |
| 8 | Optional tasks | Each passes its own check | 10 to 20 min |
| 9 | `test-7` and `test-8` at 9 seconds, on the deployed version | Both complete; fix and repeat | 12 min per round, plus fixes |

### Checkpoints

| Time | We should have |
|---|---|
| **11:00 AM** | Steps 1 to 3 finished, skeleton online |
| **1:00 PM** | Steps 4 and 5 working, portals started |
| **3:00 PM** | Steps 6 to 8 finished, full runs on the deployed version |
| **3:30 PM** | **Feature freeze.** Only fixes, submission form and practice |
| **4:00 PM** | Submitted |

**If we fall behind,** drop officer corrections first, then portal polish. Never drop restart recovery, the policy gate or the decision records.

### Who can work in parallel

| Person | Focus |
|---|---|
| A | Backend with the agent: steps 1, 4, 5 |
| B | Hosting, LLM key and limits, deployment: step 2, then 7 and 9 |
| C | Front end with the agent: step 6, then 8 |
| D | Play test cases, judge our decisions, fill in section 15, prepare the presentation |
