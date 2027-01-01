# Design rules

The look is a bank's case file under a setting sun: calm, dense and ruled with thin lines. Keep new screens consistent with this.

## Layout
- Pages are full screen. Nothing sits in a centred column: panes reach both edges and are split by 1px lines. Text inside a pane keeps `--gutter` from the edge.
- Every page starts with a tinted band (`PageBand`) that leads with one fact in `--size-hero`, never with a row of equal cards.
- Lists use the `.sheet` table. The whole row opens its item (`.row-link`). Below 720px each row becomes a small block, and no data is dropped.
- No shadows or boxes on page content. Only menus, dialogs and messages float.

## Colour
- Components use tokens from `src/styles/tokens.css`, never a colour of their own. The palette is theme C in `../color-themes.md`; do not add hues.
- Teal (`--primary`) is for actions, links and the current page. Orange (`--accent`) is only for time that is running out, and for the sun.
- A status is an icon plus words (`StatusText`), never colour alone. Work in progress has a blue dot, because blue words look like links.
- Muted text on any ground needs 4.5:1, control edges 3:1. Check both themes.
- The top bar and messages are dark in both themes through `color-scheme: dark`.

## The money line
Stolen money is always one bar in this order: frozen (solid), not frozen (striped), at honest shops (grey), cashed out (empty outline). Use `MoneyBar` or `MoneyLine`, and always write the amounts next to it.

## Type and shape
- IBM Plex Sans with Noto Sans Bengali, weights 400 and 600, sizes from the tokens. Numbers that line up use tabular figures.
- Controls have 4px corners, floating things 6px. Lucide icons come from `src/assets/icons.ts` through `AppIcon`.
- Motion is 150ms and stops for people who prefer reduced motion.

## Behaviour
- Never use the browser's `alert`, `confirm` or `prompt`. Use `ConfirmDialog` before anything hard to take back, `AppDialog` for forms, and `useToast` to say that something worked.
- Every list and page has its loading shape, an empty state that says what to do next, and an error that says how to fix it (`DataState`).
- Buttons name their action ("Save changes"), and say what they are doing while busy ("Saving…").
- If the API doesn't return something, leave it out. Never invent it.
