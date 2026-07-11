# Class Pulse — Backend

FastAPI + SQLAlchemy 2.0 async + Alembic, Postgres (Docker Compose local, Supabase em prod).
Fonte de verdade do produto: `../SCOPE.md`.

- Código, tabelas e funções em inglês; comentários em inglês e apenas quando necessário.
- `uv` para dependências e execução; `ruff` para lint/format.
- Testes: `uv run pytest` (usa o banco `classpulse_test` criado pelo compose).

## Comandos

```
docker compose up -d          # Postgres dev + test
uv run alembic upgrade head   # migrations
uv run fastapi dev app/main.py
uv run pytest
uv run python -m scripts.seed
```

## Time de Defesa

- Pre-commit (`.githooks/pre-commit`, via `git config core.hooksPath .githooks`):
  ruff check + format --check + pytest. Bypass: `git commit --no-verify`.
- O e2e do frontend sobe este backend na porta 8001 contra `classpulse_test`
  (reset de schema incluído). Não rodar `pytest` e `bun run e2e` ao mesmo tempo.
