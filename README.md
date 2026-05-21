# ClinLit

Clinical literature review web app. PRISMA-compliant, AI-assisted, source-agnostic.

**Status:** Module 1 (Foundation) implemented. See [`docs/superpowers/specs/2026-05-19-clinlit-architecture-design.md`](docs/superpowers/specs/2026-05-19-clinlit-architecture-design.md) for the architecture and [`docs/superpowers/plans/`](docs/superpowers/plans/) for per-module implementation plans.

## Quick start

```
# Bash / macOS / Linux
cp backend/.env.example .env

# PowerShell
Copy-Item backend\.env.example .env
```

Edit `.env`: set strong `POSTGRES_PASSWORD`, `SECRET_KEY` (>=32 chars), `CSRF_SECRET` (>=32 chars). Then:

```
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Then visit http://localhost:8000/health (expect `{"status":"ok"}`).

## Running tests

```
cd backend
uv sync
uv run pytest -v
```

## Documentation

- [`docs/setup.md`](docs/setup.md) — full setup including API keys (PubMed, Semantic Scholar, Unpaywall, Anthropic) — needed in later modules.
- [`docs/superpowers/specs/`](docs/superpowers/specs/) — architecture spec.
- [`docs/superpowers/plans/`](docs/superpowers/plans/) — per-module implementation plans.
- [`docs/diagrams/`](docs/diagrams/) — visual architecture diagrams.
