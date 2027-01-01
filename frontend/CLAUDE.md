# Design rules

The look is a bank's case file under a setting sun: calm, dense and ruled with thin lines. Keep new screens consistent with this.

## Layout
- The sidebar holds the city clock, the links and the account. It folds to icons, and is a top and a bottom bar on phones (`SideBar`, `PhoneBars`). New links go in `src/lib/panelLinks.ts`.
- Pages are full screen. Nothing sits in a centred column: panes reach both edges and are split by 1px lines. Text inside a pane keeps `--gutter` from the edge.
- Overview is the exception: a board of cards (`AppCard`, 12px corners, 1px border, no shadow) under a sunset banner. Each card shows its subject in its own way, never as a row of equal number boxes.
- Every other page starts with a tinted band (`PageBand`) that leads with one fact in `--size-hero`, never with a row of equal cards.
- Every table is a `DataTable`, and every list page is a `TableCard`: a card with a `FilterBar`, the table and the page numbers, starting on the band (`PageBand lap`). Never write a `<table>` by hand. The whole row opens its item, the state is a chip (`StatusText chip`), and without room for columns each row becomes a block.
- Filters are dropdowns in the `FilterBar`. Every dropdown is a `SelectMenu`, never the browser's `<select>`.
- Pages adapt with `@container page`, because the sidebar changes how much room they have. Use `@media` only for phones.
- Elsewhere, no boxes on page content, and no shadows anywhere on it. Only menus, dialogs and messages float.

## Colour
- Components use tokens from `src/styles/tokens.css`, never a colour of their own. The palette is theme C in `../color-themes.md`; do not add hues.
- Teal (`--primary`) is for actions, links and the current page. Orange (`--accent`) is only for time that is running out, and for the sun.
- A status is an icon plus words (`StatusText`), never colour alone. Work in progress has a blue dot, because blue words look like links.
- Muted text on any ground needs 4.5:1, control edges 3:1. Check both themes.
- The sidebar follows the theme like the pages do. Only the short messages (`ToastHost`) are dark in both, through `color-scheme: dark`.

## The money line
Stolen money is always one bar in this order: frozen (solid), not frozen (striped), at honest shops (grey), cashed out (empty outline). Use `MoneyBar` or `MoneyLine`, and always write the amounts next to it.

## Type and shape
- IBM Plex Sans with Noto Sans Bengali, weights 400 and 600, sizes from the tokens. Normal text is 16px, and nothing is smaller than 13px. Numbers that line up use tabular figures.
- Controls have 4px corners, floating things 6px. Lucide icons come from `src/assets/icons.ts` through `AppIcon`.
- Motion is 150ms and stops for people who prefer reduced motion.

## Behaviour
- Never use the browser's `alert`, `confirm` or `prompt`. Use `ConfirmDialog` before anything hard to take back, `AppDialog` for forms, and `useToast` to say that something worked.
- Every list and page has its loading shape, an empty state that says what to do next, and an error that says how to fix it (`DataState`).
- Buttons name their action ("Save changes"), and say what they are doing while busy ("Saving…").
- If the API doesn't return something, leave it out. Never invent it.
