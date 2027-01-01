# Current problems

Checked on 1 Jan 2027, 15:25, at commit `0440b3b`. Backend line numbers are in `backend/app/portal/routes.py` unless another file is named.

**How sure this is:** found by comparing the backend code with `docs/api.md` and the frontend code. Only B2 was also run against a real database. The website has not been tested with the real backend yet.

Order: **P1** fix before the demo, **P2** wrong or missing information, **P3** small.

## The short version

- The frontend has all planned pages, and its 94 tests pass. Those tests use sample data that follows `docs/api.md`.
- The backend has all the endpoints, but some answers differ from `docs/api.md`. That difference causes most problems below.
- Fix first: **B1, B2, B3 and F1**.

## Backend

| # | | Problem | What people see | Fix | Where |
|---|---|---|---|---|---|
| B1 | P1 | The freezes inside one case lack `case_id`, `bank`, `expires_at` and `needs` | The case page can break for any case with a freeze (see F1), and has no countdown | Send the same fields as `GET /api/freezes` | line 452 |
| B2 | P1 | A notice with a first or last day can't be saved. Confirmed: the database refuses the date because it arrives as text | "Something went wrong" | Turn the text into a date with `date.fromisoformat` | line 706 |
| B3 | P1 | The money map gives full account numbers of other banks: `id`, `from` and `to` are not masked, only `label` is | Nothing on the page, but any officer can read them in the browser's network tab. `docs/api.md` section 8 forbids it | Use the masked value, or a neutral id such as `n1`, in all three | lines 520, 545 |
| B4 | P2 | Changing a notice ignores its dates | The old dates stay | Save `starts_on` and `ends_on` too | line 723 |
| B5 | P2 | The list of notices has no `total`, `limit` and `offset` | Wrong page count, and no message when the list is empty | Use `page(...)` like the other lists | line 692 |
| B6 | P2 | One document's `in_force` looks only at withdrawal | A fake document says "In force" on its own page, while the list says its issuer has no authority | Use `force_of`, as the list does | line 834 |
| B7 | P2 | The money map has no victim account, and no arrow to Cash | The trail starts at the first receiver, and Cash stands alone without an amount | Add the victim as a node, and send the cash-outs as edges | lines 500 to 566 |
| B8 | P2 | `stolen_part` is the whole transfer, not only the stolen part | Too much stolen money on the arrows when a transfer also held other money | Send the stolen part from the ledger | line 550 |
| B9 | P2 | Always 0: unsure cases and cashed-out money on Overview | Overview shows no unsure cases, and counts cashed-out money as not frozen | Calculate them | lines 211, 217 |
| B10 | P2 | Always 0: every AI cost | The AI cost page is empty | Store each model call with its case, then add them up | lines 220, 244, 371 |
| B11 | P2 | `at_merchants` is always 0 | Money at honest shops counts as cashed out or not frozen | Calculate it | line 562 |
| B12 | P2 | `recovered` is always false | Every failure says "Not solved" | Set it when a retry or check worked | lines 864, 878 |
| B13 | P2 | `corrections_used` is always empty | An officer's correction never shows as used in a later decision | Fill it, if corrections are used at all | line 447 |
| B14 | P3 | `last_error_at` is always empty | Every bank says "No errors" on Overview | Take it from the failures | line 906 |
| B15 | P3 | A bank's case count on Overview covers only its own callers | The number differs from the list behind the link, which counts every bank involved | Count all banks involved | line 899 |
| B16 | P3 | `innocent_explanation` is always empty, and a rule's title is only its number | The decision shows less than it could, and "NB-C14, NB-C14" | Send the stored text and the document's title | lines 442, 444 |
| B17 | P3 | A notice's `updated_by` is an internal id, not a name | "Last changed by 3f2a…" | Send the officer's name | line 746 |

## Frontend

| # | | Problem | What people see | Fix | Where |
|---|---|---|---|---|---|
| F1 | P1 | The case page expects `needs` on every freeze | The page breaks while B1 is open | Accept freezes with missing fields | `CaseFacts.vue`, `CaseHeader.vue` |
| F2 | P2 | "There is no run yet" is treated as an error | A red error on Cases, Freezes, Failures and Documents before the first run | Show the normal empty page | `TableCard.vue` |
| F3 | P2 | New steps are asked for by number, but the backend numbers all steps again each time | A step can be missing or double if one is added in the middle | Load all steps each time | `useCases.ts` |
| F4 | P2 | Steps show the backend's codes as they are | `REQUEST_FREEZE` instead of "Asked for a freeze" | Translate the codes | `CaseStep.vue` |
| F5 | P2 | The Notices page needs `total` | Wrong page count while B5 is open | Count the items when there is no total | `NoticesPage.vue` |
| F6 | P3 | A decision's step has the same text as the decision below it | The reason appears twice | Use a short title for that step | `CaseTimeline.vue` |
| F7 | P3 | A missing value shows as a real one | "$0.0000" and "No errors", though the backend doesn't know (B10, B14) | Hide them until the backend sends them | `OverviewPage.vue`, `CaseFacts.vue` |
| F8 | P3 | The styles need a browser from about mid-2024 or newer | Wrong colours in older browsers | Use a current browser for the demo | `vite.config.ts` |

## Before the demo

1. Fix B1, B2, B3 and F1.
2. Start a run from the city, pointed at the deployed address ending in `/events`. Until then the city clock stays empty, which is normal.
3. Sign in as the admin, and as officers of two different banks. Open a case with a freeze, the money map, Notices and Documents.
4. Check that an officer can't open a case of a bank that isn't involved.
