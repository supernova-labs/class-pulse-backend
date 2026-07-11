# Class Pulse — Backend

Live Q&A API (Slido-style) for workshops. FastAPI + SQLAlchemy 2.0 async + Alembic,
Postgres (Docker Compose locally, Supabase in production). Product source of truth
lives in the workspace root: `../SCOPE.md`. Architecture overview and decision
records: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/adr/`](docs/adr/).

## Requirements

- Python 3.13 + [uv](https://docs.astral.sh/uv/)
- Docker (for Postgres)

## Getting started

```bash
cp .env.example .env
docker compose up -d              # dev DB (classpulse) + test DB (classpulse_test)
uv sync
git config core.hooksPath .githooks   # pre-commit: ruff + pytest before every commit
uv run alembic upgrade head
uv run python -m scripts.seed     # demo session with the workshop questions
uv run fastapi dev app/main.py    # http://localhost:8000 (docs at /docs)
```

## Tests & lint

```bash
uv run pytest        # runs against classpulse_test (never pollutes dev data)
uv run ruff format . && uv run ruff check .
```

The pre-commit hook (`.githooks/pre-commit`) runs ruff check, ruff format --check and
pytest before every commit; it requires the Docker Postgres to be up. Bypass in an
emergency with `git commit --no-verify`.

The frontend's `bun run e2e` spawns this backend on port 8001 against `classpulse_test`
(schema reset + migrations included) — don't run `pytest` and the e2e at the same time,
they share that database.

## CI/CD

Every PR runs lint, tests, an OpenAPI contract-drift check (regenerate with
`uv run python -m scripts.export_openapi > openapi.json` when the API changes) and an
ADR gate (architectural changes require a `docs/adr/` entry or the `no-adr` label).
Merging to `main` builds the image, runs migrations against Supabase and deploys to
Cloud Run (`class-pulse-api`, southamerica-east1). See `docs/adr/0001`.

## Contract

```bash
uv run python -m scripts.export_openapi > openapi.json
```

The frontend generates its TypeScript types from this schema; CI will diff it for drift.
