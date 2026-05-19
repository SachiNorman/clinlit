# ClinLit Architecture Design

**Status:** Draft — pending user approval
**Date:** 2026-05-19
**Authors:** Brainstorming session (user + Claude)

---

## 1. Executive summary

ClinLit is a web application for conducting clinical literature reviews. Users build search queries, run them against PubMed and Semantic Scholar, deduplicate and store results, screen them with AI assistance, and draft a structured PRISMA 2020-compliant report. The application is designed to ship initially as a self-hosted small-team deployment (2–20 users) and to grow into a multi-tenant SaaS without architectural rewrite.

The design's defining commitments are:

- **PRISMA-compliant by construction** — every artifact a reviewer needs (flow diagram, search-strategy archive, exclusion-reason taxonomy, inter-rater agreement) is a first-class part of the data model, not an afterthought.
- **Reproducibility-first AI** — every AI decision is stamped with versioned prompt, model, criteria, and work fingerprints; every LLM call is recorded.
- **Source-agnostic search** — a normalized query AST translates to each source's native syntax, with hit-count preview per source.
- **Evidence-table-first reports** — narrative drafting is grounded on a locked, human-reviewed evidence table; a post-generation citation verifier flags any reference not in the inclusion set.

---

## 2. Goals and non-goals

### Goals (v1)
- Multi-source literature search (PubMed + Semantic Scholar) with visual + advanced query modes.
- Deduplication with preprint↔published-version linkage.
- Saved searches with optional weekly/monthly refresh.
- AI-assisted screening via confidence-threshold mode (above threshold auto-decide, below routed to human review queue).
- PRISMA-grade reporting: per-stage counts, exportable PRISMA 2020 flow diagram, per-exclusion-reason taxonomy.
- Evidence-table-first AI report drafting with structured extraction, source-span provenance, and citation verifier.
- Per-user budgets and admin-defined caps to prevent cost runaway.
- Full audit log + prompt/model versioning.
- Portable project file export (`.clinlit` bundle) for data ownership.

### Non-goals (v1)
- Risk-of-bias instruments (RoB2, ROBINS-I, QUADAS-2) — schema slots reserved, populated in v2.
- GRADE Summary of Findings export — v2.
- Dual-reviewer screening engine (mode C) and single-reviewer engine (mode A) — UI shows them as "coming"; only confidence-threshold engine ships in v1.
- Custom data-extraction forms beyond evidence table — v2.
- Meta-analysis / forest plots — never. Users export to RevMan or R `meta`/`metafor`.
- OpenAlex + Europe PMC source adapters — v1.1+.
- Multi-tenancy — built single-tenant cleanly; migrated intentionally when a second tenant exists.
- Google Scholar — no public API, anti-scraping; not viable for a hosted service.

---

## 3. Deployment model

- **v1:** Single VPS, Docker Compose stack (web + worker + Postgres + Redis). Designed for 2–20 named users in one organization.
- **v2 (SaaS):** Same code, deployed with managed Postgres (Supabase/RDS), separated worker hosts, multi-tenant migration to be designed when a second tenant exists.

The "SaaS-ready later" anti-pattern of reserving `org_id` on every row is **explicitly avoided**. Multi-tenancy will be introduced via row-level security or schema-per-tenant in a deliberate migration, not via speculative columns.

---

## 4. System architecture

Four long-running processes in one Docker Compose stack (collapsed from five — APScheduler runs in-process in the FastAPI app, leader-elected via a Postgres advisory lock):

```
┌─────────────┐         ┌──────────────────────────┐         ┌──────────────┐
│   React     │  HTTPS  │   FastAPI web API        │  SQL    │  PostgreSQL  │
│   (Vite)    │ ──────▶ │   + in-process scheduler │ ──────▶ │              │
└─────────────┘         │   (APScheduler v3 +      │         └──────────────┘
                        │    pg advisory lock)     │
                        └────────────┬─────────────┘
                                     │ enqueue (Dramatiq)
                                     ▼
                              ┌──────────────┐         ┌──────────────┐
                              │    Redis     │ ◀────── │  Dramatiq    │
                              │   (broker)   │         │   worker(s)  │
                              └──────────────┘         └──────┬───────┘
                                                              │
                                                              ▼
                                                       External APIs:
                                                         - NCBI E-utilities
                                                         - Semantic Scholar
                                                         - Unpaywall (full text)
                                                         - Crossref (relations)
                                                         - Europe PMC (relations + OA)
                                                         - LLM provider (Anthropic default)
```

### Process responsibilities

- **FastAPI web API.** Stateless. Handles auth, CRUD for searches/screenings/reports, hit-count previews (synchronous, fast), enqueues long-running work, serves SSE job-status streams. Never makes long external calls on the request thread. Hosts APScheduler in-process; only the holder of a Postgres advisory lock runs scheduled jobs (so multiple web replicas don't double-enqueue).
- **Dramatiq workers.** Execute long-running jobs: full search retrieval, dedup, full-text resolution, AI screening, AI evidence-table extraction, AI section drafting, project-file export. Horizontally scalable.
- **PostgreSQL.** Single source of truth.
- **Redis.** Broker only; no persistent application state.

### Communication

- **React ↔ FastAPI:** REST + JSON. TypeScript client auto-generated from FastAPI's OpenAPI schema; job-status streams via Server-Sent Events (SSE) on a dedicated endpoint.
- **Web → workers:** Dramatiq messages over Redis.
- **Workers → external APIs:** through shared rate-limited HTTP clients (one per source, token-bucket implementation backed by Redis so all worker replicas share the quota).

---

## 5. Module breakdown and interfaces

### Backend modules (under `backend/app/`)

| Module | Responsibility | Key inputs / outputs |
|---|---|---|
| `auth` | Users, sessions, roles, CSRF | `User`, `get_current_user()`, `require_admin()`, CSRF middleware |
| `query` | Query AST, build/validate/normalize | `QueryAST`, `build_from_visual()`, `to_dict()` |
| `sources` | Pluggable source adapters | `SourceAdapter` ABC: `count(ast, since=None) → CountResult{value, exact: bool}`, `search(ast, page, since=None) → list[SourceRecord]` (`since` is the entry-date floor for incremental scheduled runs) |
| `works` | Canonical `Work` storage + dedup + relation resolution | `ingest(source_records) → IngestResult{new, dup, linked}`, `resolve_relations(work) → list[WorkRelation]` |
| `fulltext` | OA-only full-text resolver chain | `resolve(work) → FullText \| None` |
| `searches` | `SavedSearch` + `SearchRun` orchestration | `run_search(saved_search_id) → SearchRun` (Dramatiq actor) |
| `scheduling` | APScheduler in-process bindings | Reads `SavedSearch.schedule`, enqueues `run_search` |
| `screening` | Rounds, criteria, decisions, engines A/B/C | `ScreeningEngine` ABC: `screen(work, criteria) → Decision`; v1 ships `ConfidenceThresholdEngine` |
| `reports` | Report, evidence table, section drafts, citation verifier | `extract_table_row(work, schema)`, `draft_section(section, evidence_table)`, `verify_citations(draft, inclusion_set)` |
| `prisma` | Snapshot generation + diagram rendering | `generate_snapshot(report) → PrismaSnapshot`, `render_svg(snapshot) → bytes` |
| `llm` | Provider-agnostic client + prompt loader + cost tracking | `LLMClient.complete(prompt, model_hint, user, extra_params) → Response` (enforces caps) |
| `jobs` | Dramatiq actor registry, `Job` status rows, SSE | `enqueue(actor, args) → job_id`, `stream_status(job_id) → SSE` |
| `limits` | Admin caps + per-user budget enforcement | `check_and_reserve(user, op, est_cost_range) → Reservation` |
| `audit` | Immutable audit-event writer + middleware | `record(user, entity, action, before, after, source)` |
| `projectfile` | `.clinlit` bundle export/import | `export(user) → bytes` (Dramatiq actor); import in v1.1 |
| `api` | FastAPI routers + Pydantic schemas | One router per domain module |
| `core` | Settings, logging, db session, redis, http_client | `Settings`, `get_db()`, `get_redis()`, `get_http_client(source)` |

### Critical inter-module call graph

```
sources.SourceAdapter.search(QueryAST)  →  list[SourceRecord]
       │
       ▼
works.ingest(list[SourceRecord])  →  IngestResult
       │
       ▼  (per work, after ingest)
works.resolve_relations(work)  →  list[WorkRelation]   # Crossref + EPMC
       │
       ▼
searches.run_search()  persists SearchRun{raw_query_per_source, per_source_counts, ...}
       │
       ▼  (user creates a ScreeningRound from a SearchRun)
       │
screening.ConfidenceThresholdEngine.screen(work, criteria)
       │   ↳ idempotency_hash = sha256(criteria_v, work_v, model_v, prompt_v)
       │   ↳ calls llm.LLMClient.complete(...) — checks limits.check_and_reserve(...)
       │   ↳ records audit.record(...)
       ▼
ScreeningDecision{work_id, round_id, decision, confidence, rationale, source_quote, ...}
       │
       ▼  (user creates a Report from {ScreeningRound + include filter})
       │
reports.extract_table_row(work, schema)  →  cells with source_span provenance
                                            (human-editable; lock when ready)
reports.draft_section(section, locked_table)  →  markdown + cited [N] tokens
       │   ↳ reports.verify_citations(draft, inclusion_set)
       │       → flags any [N] not in inclusion_set as not_in_inclusion_set
       ▼
SectionDraft{markdown, citation_check, prompt_v, model_v, llm_call_id}
       │
       ▼  (user clicks "Lock report")
       │
prisma.generate_snapshot(report)  →  PrismaSnapshot (immutable)
prisma.render_svg(snapshot)       →  bytes (SVG diagram)
```

### Why this carves cleanly

- Every cross-module call is a small typed function or an ABC.
- `sources` doesn't know about `screening`. `screening` doesn't know about `reports`.
- `llm` is the only module that touches the LLM SDK.
- `limits` is the only module that knows about money.
- `audit` is the only module that writes to `audit_event`.
- Adding OpenAlex later = one new file under `sources/`.
- Adding screening mode C later = one new engine class — no schema change needed.

### Frontend modules (under `frontend/src/`)

- `api/` — generated TS client + TanStack Query hooks + SSE client.
- `auth/` — login, signup, session, CSRF token storage.
- `search-builder/` — visual builder + advanced mode + AST editor + hit-count preview.
- `searches/` — saved searches list, schedule config.
- `works/` — works list/table, filtering, pagination.
- `screening/` — criteria editor, decision queue (keyboard-driven), inter-rater agreement display.
- `reports/` — evidence table editor, section drafter, citation-flagger.
- `prisma/` — flow diagram viewer + export button.
- `admin/` — limits config, cost dashboard.
- `jobs/` — SSE-backed job-status hook used across modules.

---

## 6. Data model

~25 tables grouped by domain. All tables have `id`, `created_at`, `updated_at`; user-owned tables also have a soft-delete flag (hard delete only via the explicit GDPR endpoint). **`[v1]`** = actively populated in v1; **`[v2-slot]`** = schema-only in v1, populated in v2.

### Users & access **`[v1]`**
- **`user`** — email, password_hash (Argon2), role (`user`|`admin`).

### Search domain
- **`saved_search`** **`[v1]`** — user_id, name, query_ast (JSONB), sources (array), schedule (cron string, nullable), schedule_paused_at (nullable; auto-set after 3 consecutive scheduled-run failures), last_successful_run_at (nullable; used to compute `since` for incremental runs).
- **`search_run`** **`[v1]`** — saved_search_id, mode (`manual`|`incremental`), since (nullable timestamp used for the incremental date filter), started_at, finished_at, status, **`raw_query_per_source`** (JSONB — *the PRISMA-S archive: exact string sent to each source*), **`per_source_counts`** (JSONB), total_hits, new_works_count, dedup_count.

### Works (canonical, dedup'd)
- **`work`** **`[v1]`** — doi, pmid, semantic_scholar_id, openalex_id (nullable), normalized_title, authors (JSONB), year, abstract, journal, publication_type, content_hash. **No `user_id`** — works are shared across users (deduped globally).
- **`work_source`** **`[v1]`** — work_id, source (`pubmed`|`semantic_scholar`), source_native_id, source_record (JSONB raw payload), first_seen_at.
- **`work_relation`** **`[v1]`** — source_work_id, target_work_id, relation_type (`preprint_of`|`correction_of`|`erratum_of`). Populated from Crossref relations + EPMC `commentCorrectionList`.

### Full text **`[v1]`**
- **`full_text`** — work_id, source (`unpaywall`|`europe_pmc`|`publisher_oa`), url, content_md (nullable, lazy-fetched), license, retrieved_at, cache_ttl.

### Screening
- **`screening_round`** **`[v1]`** — search_run_id, name, mode (`single`|`confidence`|`dual`; only `confidence` active in v1), threshold, **`criteria_version`**, **`prompt_version`**, **`model_version`**, status.
- **`screening_criterion`** **`[v1]`** — round_id, name, description, weight, kind (`include`|`exclude`).
- **`screening_decision`** **`[v1]`** — round_id, work_id, decision (`include`|`exclude`|`unsure`), decided_by (`ai`|`human`), confidence, rationale, source_quote, **`idempotency_hash`**, llm_call_id (nullable). Unique on `(round_id, work_id, decided_by)`.
- **`screening_conflict`** **`[v2-slot]`** — round_id, work_id, ai_decision_id, human_decision_id, resolution_id (nullable).
- **`exclusion_reason`** **`[v1]`** — round_id, work_id, code, label.
- **`reason_taxonomy`** **`[v1]`** — round_id, code, label (per-round configurable; sensible defaults seeded).

### Reports
- **`report`** **`[v1]`** — screening_round_id, research_question, inclusion_filter (JSONB), locked_at (nullable — set when the user locks the report for export; triggers PRISMA snapshot), status.
- **`evidence_table`** **`[v1]`** — report_id, schema (JSONB column defs; default columns hardcoded; free-text columns appendable), locked_at (nullable — set when the user locks the table; section drafting blocked until set).
- **`evidence_table_row`** **`[v1]`** — evidence_table_id, work_id, cells (JSONB: per cell `{value, source_span, edited_by_human, llm_call_id}`).
- **`report_section`** **`[v1]`** — report_id, kind (`background`|`methods`|`results`|`discussion`|`conclusions`), order.
- **`section_draft`** **`[v1]`** — section_id, version, markdown, prompt_version, model_version, llm_call_id, **`citation_check`** (JSONB).

### PRISMA & risk-of-bias
- **`prisma_snapshot`** **`[v1]`** — report_id, generated_at, counts (JSONB: per-stage numbers at snapshot time).
- **`risk_of_bias_instrument`** **`[v2-slot]`** — name (`rob2`|`robins_i`|`quadas_2`), schema_json. Seeded with definitions in v1.
- **`risk_of_bias_assessment`** **`[v2-slot]`** — work_id, instrument_id, ratings (JSONB), assessor_id.

### LLM tracking & audit (reproducibility backbone)
- **`prompt`** **`[v1]`** — name, version, content_template, content_hash. Loaded from files in `backend/app/prompts/` at startup; upserted by hash.
- **`llm_call`** **`[v1]`** — user_id, prompt_id, prompt_input_hash, model, response (JSONB), tokens_in, tokens_out, cost_cents, latency_ms, request_id, error.
- **`audit_event`** **`[v1]`** — user_id, entity_type, entity_id, action, before (JSONB), after (JSONB), source (`human`|`ai`|`system`), request_id.

### Jobs & limits **`[v1]`**
- **`job`** — user_id, kind, status, progress_n, progress_total, error, dramatiq_message_id.
- **`admin_settings`** — singleton row: max_works_per_search, max_works_per_screening_round, max_monthly_llm_spend_per_user, max_concurrent_jobs_per_user.
- **`user_budget`** — user_id, month, llm_spend_cents, search_runs_count.

### Spine relationships

```
saved_search ─→ search_run ─→ screening_round ─→ screening_decision ─┐
                    │                  │                              │
                    ▼                  └─ exclusion_reason            │
                  work ←──┐                                            │
                    ▲     │                                            ▼
                    │     └── work_relation (preprint_of, ...)       report ─→ evidence_table ─→ evidence_table_row
                    │                                                  │
                  work_source                                          └─→ report_section ─→ section_draft
                    │
                 full_text
```

Every `llm_call`, `screening_decision`, `evidence_table_row.cells`, and `section_draft` carries an `audit_event` + `llm_call` reference for full provenance.

---

## 7. Cross-cutting concerns

### 7.1 Auth, sessions, CSRF
- `fastapi-users` v15.x for users + login/logout.
- Sessions as **HttpOnly + Secure + SameSite=Lax cookies**.
- CSRF defense via **synchronizer token pattern**: server issues token on login; TanStack Query interceptor adds `X-CSRF-Token` header on state-changing requests; FastAPI dependency rejects mismatches.
- Roles enum on `user`; admin-only endpoints use `require_admin` dependency.
- **Known risk:** `fastapi-users` is in maintenance mode as of 2026; a successor is being developed. Re-evaluate at v2.

### 7.2 Observability
- **Structured JSON logs** via `structlog`. No `print`.
- **Request ID** generated in FastAPI middleware; propagated into Dramatiq messages so worker logs join on it; stamped into outbound `X-Request-ID` headers.
- **LLM call tracing:** every `LLMClient.complete()` writes to `llm_call` and emits a span-shaped log entry.
- **Metrics endpoint:** `/metrics` in Prometheus format (job queue depth, per-source success rate, LLM spend per minute). Dashboards are operator-defined.

### 7.3 Secrets management
- Loading order: env vars → Docker secrets (`/run/secrets/...`) → `.env.local` (dev only).
- Pydantic Settings v2 is the single resolver.
- **Never** in Postgres.
- Required secrets: `NCBI_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY`, `UNPAYWALL_EMAIL`, `ANTHROPIC_API_KEY`, `POSTGRES_PASSWORD`, `SECRET_KEY` (session signing), `CSRF_SECRET`.

### 7.4 Rate limiting
- **External:** one `RateLimitedHTTPClient` per source, token-bucket backed by Redis so all worker replicas share the quota. Configured per source: PubMed 10/s with key (3/s without), Semantic Scholar ~100/5min without key, Unpaywall polite-pool limits.
- **Internal:** `slowapi` for login/signup brute-force; per-user concurrent-job throttle from `admin_settings`.

### 7.5 Error handling & circuit breakers
- External calls: `tenacity` retry with exponential backoff + jitter; per-call timeout (60s LLM, 30s source adapters); max 3 retries.
- **`BatchCircuitBreaker`** wraps each long-running batch (screening, extraction); pauses the batch when per-100-item error rate exceeds 25% and writes `Job.status = paused_due_to_errors` for admin review.
- **Citation verifier failure mode:** every `[N]` token is classified `verified` | `not_in_inclusion_set` | `wrong_format`. Drafts with any `not_in_inclusion_set` are saved but flagged in the UI as "review required" and **cannot be exported** until either fixed or explicitly waived (waiver recorded in `audit_event`).

### 7.6 Prompt versioning workflow
- Prompts live as files in `backend/app/prompts/` (`.md` or `.jinja`).
- At startup, each file is hashed and upserted into `prompt` table; the **hash is the version**.
- Every `llm_call` references the `prompt.id` it used; downstream artifacts (`screening_decision`, `evidence_table_row.cells`, `section_draft`) reference the `llm_call.id`.
- Old prompts stay in the table forever; old AI outputs remain reproducible.

### 7.7 PRISMA snapshot generation
Two locks structure the report workflow:
1. **Evidence-table lock** (`evidence_table.locked_at`): the user reviews AI-extracted cells, edits as needed, then locks the table. Section drafting can only begin after this lock.
2. **Report lock** (separate flag on `report`): after drafts are reviewed and citations verified, the user locks the report for export. This triggers PRISMA snapshot generation.

The snapshot walks the data and computes canonical PRISMA 2020 numbers:
```
identified per source     (from SearchRun.per_source_counts)
  → duplicates removed    (from SearchRun.dedup_count)
  → screened (T/A)        (count of ScreeningDecisions)
  → excluded with reasons (grouped by ExclusionReason.code)
  → full-text assessed    (count where full_text fetched)
  → included in synthesis (Report's inclusion_filter applied)
```
Snapshot is immutable. Diagram rendered server-side with `pydot`/`graphviz` to SVG, embeddable in the report.

### 7.8 Portable project file (`.clinlit`)
A ZIP containing:
- `manifest.json` — version, created_at, source app version, project name.
- `project.sqlite` — subset of Postgres for this user (searches, referenced works, screening rounds, decisions, reports, evidence tables, drafts, audit events, llm_calls, prompt versions).
- `README.md` — human-readable summary.
- `prisma.svg` — latest snapshot if a report exists.

Export is a Dramatiq actor. **Import** lands in v1.1 (slot reserved in v1).

### 7.9 Inter-rater reliability sampling
For the confidence-threshold engine, an admin-configurable percentage (default 5%) of all auto-decisions (both auto-include and auto-exclude, sampled independently to avoid bias toward either class) are flagged for sampled human review. The screening UI surfaces these in a dedicated queue; **Cohen's kappa** is computed continuously over the human-reviewed subset and displayed on the screening dashboard. Gives users evidence to calibrate the threshold.

### 7.10 Incremental updates (scheduled saved searches)

When a `saved_search` has a non-null `schedule` (cron expression), it runs unattended in the background. The in-process APScheduler enqueues `run_search(saved_search_id, mode='incremental')` per cron tick; Dramatiq workers execute it without blocking the UI.

**Query strategy per source.** Each `SourceAdapter.search()` accepts an optional `since` parameter and ANDs a date filter onto the user's query:
- **PubMed:** `EDAT` (entry date) range.
- **Semantic Scholar:** `publicationDateOrYear` (and any S2-supported entry-date field if available).
- **Fallback** for any source without reliable entry-date filtering: full re-query with full dedup against existing `work_source` rows.

The `since` value is `last_successful_run.started_at - 1 day` (the 1-day overlap absorbs late-indexing). The exact filtered query string is archived in `search_run.raw_query_per_source` — PRISMA-S compliance is preserved across incremental runs.

**New vs already-seen.** `works.ingest()` already returns `IngestResult{new, dup, linked}`. The UI surfaces the count as a badge on the saved-search row ("5 new since last run") and tags individual works ("new since 2026-05-12").

**Auto-rescreening of new works.** If a `screening_round` exists for this saved search and is `mode='confidence'`, new works are automatically screened with the **same** `criteria_version` + `prompt_version` + `model_version` recorded on that round. Because `idempotency_hash` is content-based, re-running is safe — already-screened works produce no-op writes. If criteria, prompt, or model version has changed since the round was created, auto-screening is paused for that saved search and the user is notified to explicitly re-screen.

**Budget guarding.** Same `limits.check_and_reserve()` flow as manual runs. If a scheduled run would exceed a user's monthly LLM budget or an admin cap, the job is recorded as `Job.status = paused_due_to_budget` with an in-app notification.

**Failure handling.** A failed scheduled run is logged and retried on the next cron tick (no auto-retry storm within a single tick). After **3 consecutive failures** the schedule is auto-paused (`saved_search.schedule_paused_at` set) and the user notified.

**Notification.** v1 ships in-app: a badge on each saved-search row and a `/recent-updates` page listing what happened across all the user's scheduled searches in the last 30 days. Email digest is v2.

**UI cadence presets.** The schedule editor offers presets (Weekly Monday 6am, Monthly 1st 6am, Custom cron) over the raw cron field. Custom mode validates the cron string and shows the next 3 fire times in the user's timezone.

---

## 8. Risks and mitigations

| # | Risk | Mitigation |
|---|---|---|
| 1 | NCBI E-utilities rate limits (3/s w/o key, 10/s w/) | Mandatory `NCBI_API_KEY`; Redis-shared token-bucket across workers; exponential backoff. |
| 2 | Semantic Scholar tighter limits | Same shared rate limiter; use `/paper/batch` endpoint where possible. |
| 3 | Preprint↔published-version dedup | System-level resolution via Crossref relations + EPMC `commentCorrectionList`; stored in `work_relation`. UI surfaces possible-duplicate hints. |
| 4 | AI hallucinated citations | Post-generation citation verifier; export blocked until verified or waived. |
| 5 | AI cost runaway | Per-user monthly budget + admin caps; cost preview (p50–p95 range) before any expensive job; `BatchCircuitBreaker` on per-batch error rate. |
| 6 | Full-text legality | OA-only resolver (Unpaywall → EPMC OA → publisher OA flag). Code-level enforcement: no paywall bypass. |
| 7 | Long screening jobs failing mid-way | Per-`Work` idempotent processing; `idempotency_hash` allows safe restart; criteria/prompt edits cleanly invalidate prior decisions. |
| 8 | Schema-migration discipline | Alembic from commit 1; additive migrations only (add columns, never drop in same release); backfill scripts as Dramatiq jobs. |
| 9 | APScheduler HA | In-process scheduler with Postgres advisory lock for leader election. |
| 10 | LLM provider lock-in | Provider-agnostic `LLMClient` with `extra_params` pass-through for Anthropic-specific features (prompt caching, extended thinking). Anthropic ships as v1 default. |
| 11 | Cookie session CSRF | Synchronizer token pattern, header-based, not automatic in `fastapi-users`. |
| 12 | `fastapi-users` in maintenance mode | Acceptable for v1 (stable + secure); plan to migrate at v2 to the successor toolkit when stable. |
| 13 | APScheduler v3 → v4 breaking changes | Pin to v3.x; migrate to v4 when stable (currently pre-release). |
| 14 | Unpaywall daily quota / downtime | Cache OA URLs in Postgres with TTL; fall through to EPMC OA on failure. |
| 15 | Source `count()` accuracy varies | `CountResult{value, exact: bool}` — adapters declare whether the number is exact (PubMed) or approximate (Semantic Scholar). UI labels approximate counts. |

---

## 9. Repository layout

```
ClinLit/
├── backend/
│   ├── app/
│   │   ├── auth/           # fastapi-users wiring, CSRF, roles
│   │   ├── query/          # Query AST + validators
│   │   ├── sources/        # base.py + pubmed.py + semantic_scholar.py
│   │   ├── works/          # ingest + dedup + WorkRelation resolution
│   │   ├── fulltext/       # resolver chain (Unpaywall → EPMC → publisher OA)
│   │   ├── searches/       # SavedSearch + SearchRun + run_search actor
│   │   ├── scheduling/     # APScheduler in-process w/ pg advisory lock
│   │   ├── screening/      # round, criteria, engines/, decisions
│   │   ├── reports/        # report, evidence_table, sections, drafts, citation_verifier
│   │   ├── prisma/         # snapshot generator + diagram renderer
│   │   ├── llm/            # client interface + claude_adapter.py + prompt_loader.py
│   │   ├── jobs/           # Dramatiq actor registry + job_status + SSE
│   │   ├── limits/         # admin_settings + budget enforcement
│   │   ├── audit/          # audit_event writer + middleware
│   │   ├── projectfile/    # .clinlit export/import
│   │   ├── api/            # FastAPI routers, one per domain
│   │   ├── core/           # settings, logging, db, redis, http_client
│   │   ├── prompts/        # versioned prompt templates (.md or .jinja)
│   │   └── main.py
│   ├── alembic/            # migrations (additive only)
│   ├── tests/              # mirrors app/ layout
│   ├── pyproject.toml      # uv-managed
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/            # generated TS client + TanStack Query hooks + SSE client
│   │   ├── auth/
│   │   ├── search-builder/ # visual + advanced + AST editor + hit-count preview
│   │   ├── searches/
│   │   ├── works/
│   │   ├── screening/      # criteria editor + decision queue + IRR display
│   │   ├── reports/        # evidence table editor + section drafter + citation flagger
│   │   ├── prisma/         # flow diagram viewer + export
│   │   ├── admin/          # limits + cost dashboard
│   │   ├── jobs/           # SSE-backed job-status hook
│   │   └── App.tsx
│   ├── package.json
│   └── Dockerfile
├── docs/
│   ├── superpowers/specs/  # this design + per-module plans
│   ├── setup.md            # API keys, env vars, first-run
│   └── architecture.md     # living doc summarizing this spec
├── docker-compose.yml      # web + worker + postgres + redis
├── docker-compose.dev.yml  # adds volume mounts + reload
└── README.md
```

---

## 10. Technology choices

| Layer | Choice | Notes |
|---|---|---|
| Backend language | Python 3.12 | Per user preference; rich scientific ecosystem. |
| Package manager | `uv` | User preference. |
| Web framework | FastAPI | Async, OpenAPI-first. |
| ORM | SQLAlchemy 2.x async | With `async_sessionmaker` + `AsyncSession`. |
| Migrations | Alembic | Additive only. |
| Auth | `fastapi-users` v15.x | In maintenance mode; migration planned for v2. |
| Background jobs | Dramatiq + Redis | Lightweight, modern, lower velocity than Celery. |
| Scheduler | APScheduler v3.x in-process | Leader-elected via Postgres advisory lock. v4 when stable. |
| Database | PostgreSQL 16+ | JSONB for AST and audit payloads. |
| Broker | Redis 7+ | Dramatiq broker, shared rate-limit buckets. |
| LLM SDK | Anthropic SDK | Default; behind `LLMClient` abstraction. |
| Default models | Claude Sonnet 4.6 (screening, extraction) / Opus 4.7 (drafting) | Model IDs `claude-sonnet-4-6`, `claude-opus-4-7`. |
| Frontend | Vite + React + TypeScript | Standard 2026 stack. |
| State / data fetching | TanStack Query | Cache + SSE-friendly. |
| Styling | Tailwind + shadcn/ui | Accessible defaults. |
| API client | OpenAPI-generated TS client | Backend and frontend types stay in sync. |
| Deployment v1 | Docker Compose on a VPS | Single host. |
| Logging | `structlog` | JSON output. |
| Metrics | Prometheus format on `/metrics` | Operator-defined dashboards. |
| Diagrams | `pydot` + `graphviz` | PRISMA flow rendering. |

---

## 11. Open questions

These intentionally remain open and will be resolved in per-module plans:

1. **Reason-for-exclusion default taxonomy** — should the seeded defaults follow PRISMA 2020's example list, Cochrane's RoB defaults, or be empty (user-defined only)? Default-empty is safest for variety of review types.
2. **Evidence table default columns** — fixed in v1 to: Study, Population, Intervention, Comparator, Outcomes, Follow-up, Risk of Bias. Confirm at module-plan stage.
3. **Free-text column behavior in evidence table** — does AI extract for them on subsequent runs, or are they purely human-filled? Likely human-only in v1; AI fills user-defined columns in v2.
4. **Project file import collision rules** — overwrite, merge, fork? Deferred to v1.1 when import lands.
5. **Inter-rater agreement sampling default** — 5% suggested; revisit after first user testing.
6. **SSE vs WebSocket for job status** — SSE chosen for simplicity (one-way is enough); revisit if bidirectional needs emerge.

---

## 12. Phased delivery (high-level)

Per-module detailed plans will follow this design. High-level v1 sequencing:

1. **Foundation** — repo scaffold, Docker Compose, auth, audit, settings, core HTTP/db/redis. (~1 week)
2. **Query + sources + works** — Query AST, PubMed + Semantic Scholar adapters, works ingest + dedup + relation resolution. (~2 weeks)
3. **Searches + scheduling + incremental updates** — SavedSearch, SearchRun orchestrator (manual + incremental modes with `since` filter), in-process APScheduler with pg advisory lock, auto-pause after consecutive failures. (~1.5 weeks)
4. **Full text** — Unpaywall + EPMC OA + publisher OA chain. (~0.5 week)
5. **LLM layer + prompt versioning + limits + budgets** — foundation for AI features. (~1 week)
6. **Screening** — criteria, confidence-threshold engine, decision queue UI, IRR sampling. (~2 weeks)
7. **Reports** — evidence table extraction + editor, section drafter, citation verifier. (~2 weeks)
8. **PRISMA** — snapshot generator, SVG renderer. (~0.5 week)
9. **Project file export** — `.clinlit` bundle. (~0.5 week)
10. **Observability polish + admin UI + docs** — metrics, dashboards, setup guide. (~1 week)

Approximate total: **10–12 weeks**. Each module gets its own detailed plan before implementation.

---

## 13. Out of scope (explicit non-features for v1)

- Google Scholar adapter (no public API; would require fragile scraping or paid third-party).
- OpenAlex + Europe PMC source adapters (planned for v1.1+).
- Risk-of-bias instruments — RoB2, ROBINS-I, QUADAS-2 (schema slots reserved; v2).
- GRADE Summary of Findings (v2).
- Dual-reviewer screening engine and single-reviewer engine (UI shows them as "coming"; v2).
- Custom data-extraction forms with dual-extraction reconciliation (v2).
- Meta-analysis, forest plots — out of scope permanently; recommend export to RevMan or R `meta`/`metafor`.
- Multi-tenancy (`org_id` everywhere) — to be designed when a second tenant exists.
- Mobile-native apps (responsive web only for v1).
- Project file import (v1.1).
