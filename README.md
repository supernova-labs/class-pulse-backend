# Class Pulse — Backend

Live Q&A API (Slido-style) for workshops. FastAPI + SQLAlchemy 2.0 async + Alembic,
Postgres (Docker Compose locally, Supabase in production). Product source of truth
lives in the workspace root: `../SCOPE.md`.

## Requirements

- Python 3.13 + [uv](https://docs.astral.sh/uv/)
- Docker (for Postgres)

## Getting started

```bash
cp .env.example .env
docker compose up -d              # dev DB (classpulse) + test DB (classpulse_test)
uv sync
uv run alembic upgrade head
uv run python -m scripts.seed     # demo session with the workshop questions
uv run fastapi dev app/main.py    # http://localhost:8000 (docs at /docs)
```

## Tests & lint

```bash
uv run pytest        # runs against classpulse_test (never pollutes dev data)
uv run ruff format . && uv run ruff check .
```

## Contract

```bash
uv run python -m scripts.export_openapi > openapi.json
```

The frontend generates its TypeScript types from this schema; CI will diff it for drift.
