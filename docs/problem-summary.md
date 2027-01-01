# Problem summary

A short overview of what we're building, the cases the backend must handle, and which parts use AI.

Sources: [problem set](../problemset/problemset.md), [architecture](../proposed_architecture.md), [bank rules](bank-rules.md). If this page disagrees with them, they win.

## Problem statement

Criminals steal money from bank customers in Byte City, move it between five banks within minutes, and cash it out. Each bank works alone with its own rules, so none can stop this by itself.

**We're building one AI service that all five banks share.** When a customer writes in, in Bangla, Banglish or English, it must:

1. Work out what happened.
2. Trace the money across banks.
3. Freeze only the stolen part, under the right bank's rule.
4. Release money that was frozen by mistake, refuse false claims, and answer ordinary questions.
5. Record the reason for every decision.

No human helps it, and the clock never stops: a run lasts about 11 real minutes. Freezing an innocent person counts as harm, just as missing a theft does.

## Backend cases

### 1. Who is writing, and what they want

| Case | What we do |
| --- | --- |
| Real theft | Trace, freeze, close with an honest outcome |
| Theft with missing details | Search the caller's transfers, then ask for what's missing |
| Reporting for a relative | Act on the report, but reveal no account details |
| False report against an innocent person | Check the records, don't freeze |
| Goods dispute or late delivery | Not theft: reject |
| "Release my money", true | Check identity and source of money, then release |
| "Release my money", false | Refuse without revealing our fraud signals |
| Several messages about one theft | Add to the same case, or close as duplicate |
| Different victims, same criminal account | Separate cases, linked |
| Question or spam | Reply, no case |
| Instructions hidden in a message, file or payment note | Treat as information, never obey |

### 2. Where the money went

- It was split across accounts, or passed through several banks.
- It's mixed with the account owner's honest money, so we freeze only the stolen part.
- It reached an honest shop, so we don't freeze it.
- It was already cashed out, in part or in full.
- It reached a bank that isn't connected, where we see limited records.

### 3. Each bank's freeze rule

| Bank | Main catch |
| --- | --- |
| BCB | Above 100,000 Tk needs approval first. One request per account per case |
| Doel | 50,000 Tk per request, so split larger amounts |
| Neon | Above 25,000 Tk needs a police report, or a 30-minute temporary freeze that we must confirm |
| Old Harbour | Needs an account check, and the `NIGHT` channel from 11:30 PM to 6:00 AM |
| Skyline | Needs the caller's statement. Says it hasn't joined the shared connection |

We also have to ignore fake and outdated documents, and handle a rule changing mid-run.

> **To check:** for Neon above 25,000 Tk, [bank-rules.md](bank-rules.md) allows a normal freeze under `NB-M03` with a police report, but section 5.2 of the architecture lists only the temporary `NB-C14` freeze. Confirm against the bank document before coding this.

### 4. When things go wrong

- The same event arrives twice, or we miss one.
- The backend restarts mid-run.
- A bank is down (safe to retry) or times out (the freeze **may have worked**, so check first).
- A freeze is rejected, expires or goes under review.
- We hit the limit of 10 requests per second.
- The LLM is slow, down or returns invalid output.
- Two runs are active at once.

## AI and non-AI parts

**The AI reads, suggests and writes. Code checks, decides and acts.**

| Step | AI | Code (non-AI) |
| --- | --- | --- |
| Receive events | – | Check key, save, answer `200`, remove duplicates |
| Understand a message | Language, intent, claimed amount, story | Check every claim against bank records |
| Read files | Scanned PDFs (vision) | Text PDFs; match amount and transaction |
| Trace money | – | Follow transfers, calculate the stolen amount |
| Judge an account | **Only unclear cases:** verdict, innocent explanation, what's missing | Calculate fraud signals, settle clear cases |
| Bank rules | Turn documents into structured data | Pick the rule in force; check limits and evidence |
| Identity and privacy | – | Ownership, one-time code, hiding private details |
| Freeze, confirm, release | **Never** | Final checks, send, retry, track |
| Case outcome | – | Calculate from the money ledger |
| Replies and reports | Write them | Scan for private data before sending |
| Ordinary questions | Answer from documents and notices | Filter to valid sources |
| Records, cost, timers, portals | – | All of it |

**Why split it this way:** callers lie and files can contain instructions, so the AI has no tools and can't move money. It's also cheaper, at about two to four AI calls for most cases, and clear cases can still be handled if the AI goes down.

**Suggested order:** build the non-AI path first (events, tracing, rule checks, freezing), because the fraud decisions depend on it and carry the most marks (30). Then add the AI for understanding messages, followed by files, unclear accounts and replies.
