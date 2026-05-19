# ClinLit Setup

## Prerequisites
- Docker + Docker Compose v2.
- (For local backend dev outside Docker) Python 3.12 + `uv`.

## Environment variables

ClinLit loads config in this order: env vars → Docker secrets → `.env.local`. Required variables:

| Name | Description | Where to get it |
|---|---|---|
| `POSTGRES_DB` / `POSTGRES_USER` / `POSTGRES_PASSWORD` | Database connection | Choose your own. Password should be strong. |
| `SECRET_KEY` | Session/JWT signing key | At least 32 random chars. `openssl rand -hex 32` |
| `CSRF_SECRET` | CSRF token signing | At least 32 random chars. `openssl rand -hex 32` |
| `LOG_LEVEL` | `DEBUG`/`INFO`/`WARNING`/`ERROR` | Optional; default `INFO` |
| `ENVIRONMENT` | `development`/`production`/`test` | Optional; default `development` |

### External API keys (needed from Module 2 onward — not required for Module 1)

| Name | Description | Where to get it |
|---|---|---|
| `NCBI_API_KEY` | Lifts PubMed E-utilities to 10 req/s (vs 3 req/s) | https://www.ncbi.nlm.nih.gov/account/settings/ |
| `SEMANTIC_SCHOLAR_API_KEY` | Higher rate limits | https://www.semanticscholar.org/product/api |
| `UNPAYWALL_EMAIL` | Polite-pool identifier | Your email; no signup needed |
| `ANTHROPIC_API_KEY` | LLM provider | https://console.anthropic.com/ |

## First-run sequence

1. `cp backend/.env.example .env` (PowerShell: `Copy-Item backend\.env.example .env`)
2. Edit `.env`: set strong `POSTGRES_PASSWORD`, `SECRET_KEY`, `CSRF_SECRET`.
3. `docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build`
4. The web container runs `alembic upgrade head` automatically on start.
5. Smoke test: `curl http://localhost:8000/health` → `{"status":"ok"}`.

## Local backend development (outside Docker)

```
cd backend
uv sync
docker compose up -d postgres redis
```

Create `backend/.env.local`:

```
POSTGRES_HOST=localhost
POSTGRES_DB=clinlit
POSTGRES_USER=clinlit
POSTGRES_PASSWORD=devpassword
REDIS_HOST=localhost
SECRET_KEY=<32+ chars>
CSRF_SECRET=<32+ chars>
```

Then:

```
uv run alembic upgrade head
uv run uvicorn --factory app.main:create_app --reload
```

## Creating the first user

The first user registers via `POST /auth/register`. To promote to `admin`:

```
docker compose exec postgres psql -U clinlit -d clinlit -c "UPDATE \"user\" SET role='admin' WHERE email='you@example.com';"
```

(An admin-promotion CLI lands in a later module.)
