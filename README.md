# Golden Hour · StackoverflowReturns

An AI service that Byte City's banks share to trace and freeze stolen money before it is cashed out.
The full brief is in [problemset/problemset.md](problemset/problemset.md), and our plan is in [proposed_architecture.md](proposed_architecture.md).

## Layout

| Path | Purpose |
| --- | --- |
| `backend/` | Event API and case engine (folders ready, code not started) |
| `backend/app/llm/` | Everything that calls a language model. Start with [its guide](backend/app/llm/README.md) |
| `frontend/` | Admin panel and bank portal, in Vue. See [frontend/README.md](frontend/README.md) |
| `docs/` | [API reference](docs/api.md), [bank rules](docs/bank-rules.md) and diagrams |
| `data/` | Downloaded bank documents. Local only, not committed |

## Local setup

1. Copy `.env.example` to `.env` and choose a `POSTGRES_PASSWORD`. Use the same password in `DATABASE_URL`.
   If port 5432 is already in use, change `POSTGRES_PORT` and the port in `DATABASE_URL`.
2. Start the Test Runner:

   ```
   docker run -d --rm --name byte-city -p 127.0.0.1:12027:12027 --add-host=host.docker.internal:host-gateway naim145/byte-city-test-runner
   ```

3. Open http://localhost:12027 and register with the shared team name and team reference.
   The event API URL is `http://host.docker.internal:8000/events`.
4. Put the key it shows in `.env` as `CITY_KEY`.
5. Start Postgres: `docker compose up -d postgres`
6. Install the backend and run its tests. `uv` downloads Python 3.12 if you don't have it:

   ```
   cd backend
   uv sync
   uv run pytest
   ```

## Run everything in Docker

One small image holds the backend and the built front end. It runs the migrations when it starts.

```
docker compose up -d --build
```

- Open http://localhost:8000 for the portal. Events go to `/events`, and the health check is `/healthz`.
- For a Test Runner on this computer, set `DOCKER_CITY_URL` in `.env`, as in `.env.example`. For the Evaluator,
  leave it empty and set `CITY_URL`.
- Stop a backend that you started by hand first: both use port 8000, and only one may work on a run.
- On a host without Compose, build the `Dockerfile` and set the variables from `.env.example`. The image listens on
  `PORT`. Run one copy only, always on.
