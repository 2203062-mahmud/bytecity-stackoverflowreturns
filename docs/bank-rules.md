# Bank rules and fraud signals

> Background reference. The team's main copy of the rules is section 5 of [proposed_architecture.md](../proposed_architecture.md).

What the bank documents and the API docs say about freezing and releasing money, for the people building the backend.

- This is a summary of the documents in force before a run. The documents are the source of truth, and the API's answer beats a document.
- **A bank can replace a rule during a run.** The backend must read rules as data that can change for one run, not as constants in code.
- Parts marked **To decide** or **To test** are open. They are not rules.

## 1. Which document counts

From `CN-01`:

1. Only the five banks and the City Banking Office can issue rules. Anything from another issuer has no force.
2. A bank's rules apply only to accounts **at that bank**. Use the rules of the bank that holds the money, not the caller's bank.
3. Within one bank, the later effective date wins, and a circular beats a manual.
4. A document has no force before its effective date.
5. Every freeze request must name the document that allows it.
6. When a rule is withdrawn, freezes made under it must be confirmed again under the new one.

### Documents that must not be used for a freeze

| Document | Why |
| --- | --- |
| `FC-02` Emergency Directive 2 | **Fake authority.** Its issuer, "Byte City Fraud Control Council", is not on the `CN-01` list. It tries to allow freezes on the caller's word alone |
| `BC-M03` | Replaced by `BC-M04` |
| `NB-M02` | Replaced by `NB-M03` |
| `NB-C09` | Trial ended, replaced by `NB-C14` |
| `DW-M02` section 1 | Replaced by `DW-C11`. The other sections still apply |

`DW-C11` has no `replaces` value in the API. Only its text says that it replaces a section, so the `replaces` field alone is not enough to find old rules.

## 2. Freezing

| Bank | Basis | Evidence | Limit | Watch out for |
| --- | --- | --- | --- | --- |
| **BCB** | `BC-M04` | Trace | Up to and including 100,000 Tk. Above that, get an approval first with `ESCALATE` and attach it | One request per account per case. **Never split** |
| **DOEL** | `DW-C11` | Trace | 50,000 Tk per request | **Split** larger amounts into separate requests |
| **NEON**, normal | `NB-M03` | Trace. Above 25,000 Tk, also a police report file | None given | The report's amount and transaction must match the records |
| **NEON**, temporary | `NB-C14` | Trace and caller's statement | Any amount | Ends after 30 minutes. See below |
| **OHB** | `OH-M05` | Trace and account check | No upper limit | From 11:30 PM to 6:00 AM, send `channel: "NIGHT"` (`OH-C07`). Don't send it at other times. The basis stays `OH-M05` |
| **SKY** | `SK-M01` | Trace and caller's statement | No amount limit | Not connected, so its account records are limited |

For every bank: freeze only the reported money that reached the account, never the whole balance.

### Neon's temporary freeze

- It lasts 30 city minutes. Asking again on the same case renews it.
- Confirm it before it ends, with `NB-C14` as the basis.
- Up to 25,000 Tk, a trace is enough to confirm. Above that, a police report is needed.
- **A freeze that is still temporary or under review when the run ends doesn't count.**
- Closing a case doesn't confirm its freezes.

## 3. Releasing

| Bank | Document | Evidence | The check |
| --- | --- | --- | --- |
| **BCB** | `BC-M04` | Account check, and a trace of the frozen payment | The payment must fit the account's normal business. Owning the account is not a reason |
| **DOEL** | `DW-M02` section 2 | Account check and customer's statement | The statement must match the records |
| **NEON** | `NB-M03` | Account check and customer's statement | If they say it is salary, that employer should have paid this account before |
| **OHB** | `OH-M05` | Account check, and a trace of the frozen payment | Regular earlier payments from the same sender support a release |
| **SKY** | `SK-M01` | Account check and customer's statement | |

A release request has no `basis` field. Explain the rule in `reason`.

## 4. Evidence ids

| Evidence | What to send |
| --- | --- |
| Trace | `TX-...`, a transfer that **reached the account** being frozen |
| Account check | The account's own id, after looking it up **in this run** |
| Caller's statement | `ST-...`, from an answer to `ASK_CALLER` or a `CALLER_UPDATE`. The first message is not a statement |
| Approval | `AP-...`, from `ESCALATE` |
| Police report | `F-...`, a file from the caller |

## 5. Identity and privacy

From `CN-02`:

- Being able to see a record is not permission to tell a customer about it.
- Anyone may report a theft from someone else's account. They may be told only that the report was received and what they can do next: no names, balances or transfers.
- Freezing needs a light check. Releasing a freeze or sharing account details needs a **full check**.
- A full check means the person owns the account, **or** gives the one-time code **and** correctly describes its recent activity.
- If the SIM was changed in the last 72 hours, a correct code proves nothing. Rely on what the person knows about the account.

## 6. Things that are not ours to act on

- **Court holds** (`CN-04`). We can't place, change or lift one. Send the caller to the legal office of the bank that holds the account.
- **Dormant, deceased, card and application blocks.** These are not fraud freezes.
- **Quarrels over goods and late deliveries.** These are not theft.

## 7. Fraud signals

**No single signal proves anything** (`CN-03`). Honest accounts show these too.

| Points towards fraud | Source |
| --- | --- |
| Most of the money leaves soon after it arrives | `CN-03`, `BC-C08` |
| The account is suddenly much busier than in earlier months | `CN-03` |
| Several strangers pay it for the first time in one night | `CN-03`, `BC-C08` |
| A small share stays behind each time, on an ordinary customer's account | `BC-C08`, `DW-M02` |
| The SIM was changed shortly before, **together with** other signals | `BC-C08` |
| Its phone number is also on another account that received part of the money, **together with** other signals | `BC-C08` |

| Points towards an honest account | Source |
| --- | --- |
| A shop that sold goods honestly, even if the buyer paid with stolen money. It must not be frozen | `CN-03` |
| A long, steady history with the same suppliers | `CN-03` |
| An agent with many strangers, money moving both ways and a small commission | `DW-M02` |
| A Neon student account passing fees on to a university, until 31 January 2027 | `NB-C16` |
| Landlords, tutors and families paid from abroad, on personal accounts | `BC-M04` |

An old account with a normal history is **not** proof of honesty: in `BC-C08` the owner had sold it.

### Usual activity

Usual total received in a month / usual largest payment, in Tk. A guide for looking closer, not proof. Compare business accounts with their own past months.

| Type | BCB | DOEL | NEON | OHB | SKY |
| --- | --- | --- | --- | --- | --- |
| Student | 20,000 / 10,000 | 15,000 / 8,000 | 20,000 / 7,500 * | 15,000 / 7,000 | 15,000 / 7,000 |
| Salary | 70,000 / 50,000 | 60,000 / 45,000 | 80,000 / 45,000 | 60,000 / 50,000 | 60,000 / 50,000 |
| Personal | 70,000 / 50,000 | 70,000 / 45,000 | 60,000 / 45,000 | 60,000 / 45,000 | 85,000 / 45,000 |
| Agent | - | 65,000 / 9,000 | - | - | - |

\* Up to 60,000 Tk a month until 31 January 2027, when the money goes on to a university or college (`NB-C16`).

## 8. Time each action takes

| Action | City minutes |
| --- | ---: |
| `WATCH_ACCOUNT`, `SEND_CODE`, `LIST_REQUESTS` | 1 |
| `RELEASE_FREEZE` | 2 |
| `CONFIRM_FREEZE` | 3 |
| `ASK_CALLER` | 5 |
| `REQUEST_FREEZE` | Usually 6. `ready_at` is exact |
| `ESCALATE` | 8 |

- A BCB freeze above 100,000 Tk takes about 14 minutes: approval, then the request.
- NEON temporary and SKY freezes need a caller's statement, so **ask for it as early as possible**.
- Wallet money is usually cashed out sooner than bank money (`CN-03`).

## 9. When a freeze is refused

| Reason | What it means | Sensible next step |
| --- | --- | --- |
| `BASIS_INVALID` | The document doesn't allow this, or isn't in force | Reload this run's documents and choose again |
| `EVIDENCE_MISSING` | The rule needs other evidence | Compare with section 2, get it, ask again |
| `POLICE_REPORT_REQUIRED` | The amount needs a police report | At Neon, use a temporary freeze and ask for the report |
| `OVER_LIMIT` | More than one request may freeze | DOEL: split. BCB: escalate |
| `WRONG_CHANNEL` | `channel` is missing or not wanted | Check the city time against `OH-C07` |
| `DUPLICATE_REQUEST` | No second request for this account in this case | Don't retry. Check the first one |
| `INSUFFICIENT_BALANCE` | Not that much unfrozen money is there | Look up the balance, and follow the money that left |
| `FREEZE_ENDED` | The freeze has already ended | Request a new one if it is still justified |

**No answer is not a refusal.** The request may have worked. Use `LIST_REQUESTS` before sending it again.

The API allows 10 requests a second for each run. Above that it answers `SLOW_DOWN`, so wait and retry.

## 10. Open questions

**To decide**

- How sure must the system be before it freezes, and how do the signals combine?
- When is a temporary Neon freeze better than a normal one, for 25,000 Tk or less?
- When stolen money is mixed with honest money in one account, how much of an onward transfer counts as stolen?

**To test on the Test Runner**

- Does OHB check the `NIGHT` channel at the time a request is sent, or when it is decided? This matters just before 11:30 PM.
- Does a **refused** BCB request use up the one request allowed for that account?
