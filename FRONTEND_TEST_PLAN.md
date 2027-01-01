# Frontend test plan

For the website on the real backend. Go from top to bottom. **Short on time? Do parts 1 to 3 only (about 8 minutes).**
Write down for each fault: the page's address, what you did, what you saw, and a screenshot.

## 0. Get ready (2 min)

- [ ] The latest `main` is deployed, and `/healthz` says `"status":"ok"`.
- [ ] You have the admin's email and password (`ADMIN_EMAIL`, `ADMIN_PASSWORD` of the deployment).
- [ ] Use two browsers, or one normal and one private window: **A** for the admin, **B** for an officer. One browser can hold only one sign-in.
- [ ] Press F12 and keep the **Network** tab open. Look for red lines with status 500.
- [ ] Don't sign in more than 8 times in a minute. The backend then refuses for a while, which is normal.

## 1. Before a run starts (1 min)

| # | Who | Do | Expect |
|---|---|---|---|
| 1.1 | A | Sign in with a wrong password, then the right one | "The email or password is wrong", then Overview |
| 1.2 | A | Open Overview, Cases and Freezes | "No run yet" (only if there has never been a run), no red error |
| 1.3 | B | "Ask for access": choose Neon Bank, fill in all fields, "Send request" | "Waiting for approval" |
| 1.4 | A | Banks: the officer is in "Waiting for your approval". Click **Approve** | A message appears, and B opens the portal by itself within about 5 seconds |

Repeat 1.3 and 1.4 for a second bank, in another private window. You need two banks for part 3.

## 2. During a run, as the admin (4 min)

Start the run from Byte City, pointed at the site's address ending in `/events`.

| # | Page | Check |
|---|---|---|
| 2.1 | Sidebar | The city time appears within seconds and moves. The minutes left go down |
| 2.2 | Overview | "Run … is running". Numbers change without a reload. Click one row in each card: it opens the right page |
| 2.3 | Cases | New cases appear by themselves. Try each filter, then "Clear filters". Click a row, then "All cases": the filters are kept |
| 2.4 | **One case with a freeze** | Headline and money line agree. The time left goes down. The money map goes from the victim to cash. Open "All transfers" |
| 2.5 | Same case, steps | Steps in order and in plain words. Each decision has a reason, signals and a bank rule. The rule's link opens |
| 2.6 | Freezes | The one that ends first is on top. Its time left matches the case page |
| 2.7 | Failures | Each row opens its case. "Not solved" everywhere is a known backend fault (B12) |
| 2.8 | AI cost | The total is above $0 once the AI has worked. The cases have costs |
| 2.9 | Documents | Search by number. A document from an unknown issuer says "Issuer has no authority", in the list **and** on its own page. A PDF opens |

## 3. What each bank may see (3 min): the most important part

Take a case where the money went from bank 1 to bank 2.

| # | Who | Do | Expect |
|---|---|---|---|
| 3.1 | Officer of the caller's bank | Open the case | The caller's name and message. Accounts of other banks look like `NB-••71` |
| 3.2 | Officer of the other bank | Open the same case | **No** caller name or message, and a note that explains it. Only decisions about their own accounts |
| 3.3 | Officer of a bank that isn't involved | Paste the case's address | "This case doesn't exist, or your bank isn't involved in it" |
| 3.4 | Any officer | Change the address to `/admin` | Back to their own portal |
| 3.5 | Any officer | F12, Network, open the `money-map` answer | No full account number of another bank |

## 4. Actions that change something (3 min)

| # | Who | Do | Expect |
|---|---|---|---|
| 4.1 | Officer | In a case: "Correct this decision", choose a verdict, write why, save | "Correction saved", and it's still there after a reload |
| 4.2 | Officer | Notices: add one **without dates**, change its text, remove it | A message each time. Removing asks first |
| 4.3 | Officer | Add a notice **with** a date | Works only after backend fault B2 is fixed. Until then: an error, and your text stays |
| 4.4 | A | Banks: "Suspend portal", press Cancel, then do it again and confirm | Cancel changes nothing. After confirming, the officer's portal closes at their next click or update |
| 4.5 | A | "Open portal again" | The officer gets back in by themselves |
| 4.6 | A | Reject a new officer, then "Approve after all" | The officer sees "rejected", and later the portal |
| 4.7 | Both | Sign out, then press the browser's Back button | The sign-in page. No data is shown |

## 5. When the run ends (1 min)

- [ ] The sidebar says the run is over, and the time stops.
- [ ] Closed cases show their outcome, the message to the caller and the report to the bank.
- [ ] Start a second run: the site switches to it. The run picker still opens the first one.

## 6. Look and feel (2 min, last)

- [ ] Light and dark theme, and the choice stays after a reload.
- [ ] On a phone: Overview, one case, and Banks. Nothing is cut off.
- [ ] Reload on a case page: the same page comes back, not a 404.
- [ ] Turn the internet off for 10 seconds: a clear message appears, the old data stays, and it recovers.

## Known faults: don't spend time on these

See `CURRENT_PROBLEMS.md`. Notices with dates fail, cashed-out money is missing on Overview, failures always say "Not solved", and a bank's case count on Overview covers only its own callers.

## How bad is a fault?

- **Fix now:** a blank page, an officer sees another bank's data, can't sign in, or wrong money amounts.
- **Fix if there's time:** an action fails but the page still works.
- **Leave it:** wording, spacing or colours.
