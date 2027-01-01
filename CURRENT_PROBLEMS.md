# Current problems

Checked on 1 Jan 2027, 15:30, at commit `a9cfa1b` plus the uncommitted frontend fixes. Every page was opened on the real backend with sample data, as the admin and as officers of two banks. No page crashed.

Line numbers may have moved a little. They are in `backend/app/portal/routes.py`.

## Fix before the demo

**B2: a notice with a first or last day can't be saved.** The backend answers with an error. Notices without dates work.

## Still open, all in the backend

| # | | Problem | What the frontend does about it | Fix | Where |
|---|---|---|---|---|---|
| B1 | P3 | The freezes inside one case lack `case_id`, `bank`, `expires_at` and `needs` | countdown and page work anyway | Send the same fields as `GET /api/freezes` | line 452 |
| B2 | P1 | A notice with a first or last day can't be saved. Confirmed: the database refuses the date because it arrives as text | nothing, only the backend can fix it | Turn the text into a date with `date.fromisoformat` | line 706 |
| B4 | P2 | Changing a notice ignores its dates | nothing, only the backend can fix it | Save `starts_on` and `ends_on` too | line 723 |
| B5 | P3 | The list of notices has no `total`, `limit` and `offset` | page count works anyway | Use `page(...)` like the other lists | line 692 |
| B6 | P3 | One document's `in_force` looks only at withdrawal | page shows the right status anyway | Use `force_of`, as the list does | line 834 |
| B9 | P2 | Always 0: unsure cases and cashed-out money on Overview | unsure cases are counted from the list; cashed-out money is still missing | Calculate them | lines 211, 217 |
| B12 | P2 | `recovered` is always false | nothing, only the backend can fix it | Set it when a retry or check worked | lines 864, 878 |
| B14 | P3 | `last_error_at` is always empty | nothing, only the backend can fix it | Take it from the failures | line 906 |
| B15 | P3 | A bank's case count on Overview covers only its own callers | nothing, only the backend can fix it | Count all banks involved | line 899 |
| B16 | P3 | `innocent_explanation` is always empty, and a rule's title is only its number | nothing, only the backend can fix it | Send the stored text and the document's title | lines 442, 444 |
| B17 | P3 | A notice's `updated_by` is an internal id, not a name | the id is hidden | Send the officer's name | line 746 |

## Solved

- **Backend:** B3 (account numbers of other banks in the money map), B7, B8, B10, B11 and B13.
- **Frontend:** F1 to F7. F8 only means: use a browser from mid-2024 or newer.
