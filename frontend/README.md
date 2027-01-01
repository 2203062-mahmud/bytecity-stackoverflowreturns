# Front end

Vue 3, Vite and TypeScript. One app with two panels: `/admin` for our company and `/bank` for each bank's officers.
It follows [docs/api.md](../docs/api.md).

## Commands

| Command | What it does |
| --- | --- |
| `npm install` | Install packages |
| `npm run dev` | Dev server on port 5173, using the backend on port 8000 (change it with `BACKEND_URL`) |
| `npm run dev:mock` | The same, with invented data and no backend |
| `npm test` | Tests |
| `npm run build` | Type check, then build into `dist/` |

With `dev:mock`, sign in with any password as `admin@example.com`, `bcb@example.com`, `neon@example.com` or
`pending@example.com`. The mock lives in `mock/` and is never part of the build.

## Where things go

| Path | Holds |
| --- | --- |
| `src/lib/` | Plain code without Vue: API calls, types, labels, formatting, access rules |
| `src/composables/` | Loading, polling and changing data. Pages use these and never call the API directly |
| `src/components/`, `src/layouts/` | Shared pieces |
| `src/styles/` | Colours, sizes and how plain HTML looks. The design rules are in [CLAUDE.md](CLAUDE.md) |
| `src/pages/` | `auth`, `admin`, `bank`, and `shared` for pages that both panels use |

- `useResource` loads and polls data, and `useAction` runs a change. Build new composables on these two.
- `useSession` holds the signed-in user. The router watches it and moves the user when it changes, so pages never
  redirect by themselves.
- Hiding something here is not security. The server must leave out what a bank may not see.

## Deployment

The backend serves `dist/`. Any path that isn't `/api`, `/events`, `/healthz` or a file must return `index.html`, or
reloading a page such as `/bank/cases/…` gives a 404.
