# MathHub

MathHub is a graduation project for mathematical modeling courses and competitions. Product scope and acceptance criteria are in [the implementation document](docs/MathHub-实施文档.md); list pagination is specified in [docs/Pagination-Contract.md](docs/Pagination-Contract.md) (approved v0.2; see its section 13 for decisions); development rules are in [AGENTS.md](AGENTS.md).

## Current phase

Phase 11 (completed): pagination, search and platform hardening. B1/B2 introduced offset pagination across course, resource, session, user and competition lists with a legacy compatibility window and an admin-only `mathhub.pagination.legacy` counter. B3 adds authenticated global search, “latest resources” on the landing page, directory filters, and removes the 100-row bound from resource management and knowledge management. B4 adds self-service account settings (profile edit, password change with throttling and session rotation) and an admin course-authorization console (course list with owners/member counts, membership and ownership changes). The pagination contract is in [docs/Pagination-Contract.md](docs/Pagination-Contract.md); verification is in `docs/Acceptance-Checklist.md` sections 10–13. Deployment hardening (B5) is intentionally descoped for the graduation demo: the deliverable runs single-machine HTTP on 8081 with backups, log rotation and health checks; HTTPS, Redis and Prometheus remain optional future work documented in [docs/Deployment-Window-B5.md](docs/Deployment-Window-B5.md).

Phase 12 batch A+B (delivered) adds AI-written interpretation with numeric back-checks, an optional AI section in the Word report, and per-dataset run history/replay. The 2026-12-13 engineering hardening pass adds Compose healthchecks/dependency ordering, project-scoped container names, CI Compose validation, resource-preview tests and modal focus management; see [docs/Quality-Polish-2026-12-13.md](docs/Quality-Polish-2026-12-13.md). Implementation and full-stack E2E are verified both locally and through Docker Compose (project `mathhub-accept`; Flyway V1–V8, SPSS tool entry, 2024–2026 competition items, imported course materials and AI answers with citations). See [the Docker acceptance record](docs/analysis/09-Docker验收与内容更新.md) and [the runbook](docs/analysis/08-验收运行手册.md): CSV/XLSX dataset upload, variable profiling, deterministic statistical analyses in the Python AI service, AI-written interpretation with number back-checks, and Word three-line-table report export. The Spring authorization boundary stays in charge of dataset visibility and report downloads; raw data rows never reach the LLM. Contracts are in [docs/analysis/02-技术方案与最小化改动.md](docs/analysis/02-技术方案与最小化改动.md) and the batch plan in [docs/analysis/06-批A实施计划与进度.md](docs/analysis/06-批A实施计划与进度.md); the executable POC is in [prototype/ai-analysis-poc/](prototype/ai-analysis-poc/README.md).

The portal design tokens and motion rules live in `frontend/src/design-system/`; the home page uses a restrained animated mesh hero, reduced-motion support, a searchable/filterable tool strip, and a shared `ToolIcon` component. Tool marks come from `simple-icons`; see `frontend/src/assets/tool-logos/README.md` for source and trademark notes. The home page reads competitions from `/api/v1/competitions` and, for signed-in users, shows their real courses (signed-out visitors see labeled example course cards). The small graph preview on the home page is a static illustration, while `/graph` reads live data; `admin` accounts now have a user-management and audit workspace at `/admin`.

## Defense materials

- [Defense material index](docs/defense/README.md)
- [MathHub defense deck (PPTX)](docs/defense/MathHub-毕业设计答辩.pptx)
- [Editable architecture diagram](docs/defense/mathhub-architecture.drawio)

## Local development

Requirements: Node.js 20.19+ or 22.12+, npm, JDK 21, Maven 3.9+, and Docker Compose.

Start MySQL from the project root (the example credentials are for local development only; change them for any shared or deployed environment):

```powershell
docker compose up -d mysql
```

On the first API startup, Flyway applies `backend/src/main/resources/db/migration/V1__initial_schema.sql`.

```powershell
cd frontend
npm install
npm run dev
```

The portal is served at `http://localhost:5173`.

Interactive regression checks live in `frontend/e2e` and run against a seeded database (one course with a published PDF, competition `cmcm` items, and one account per role). Install Chromium once, then provide credentials through environment variables:

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = "D:\AppData\Local\ms-playwright"
cd frontend
npx playwright install chromium
$env:MATHHUB_STUDENT_USER = "student01"; $env:MATHHUB_STUDENT_PASSWORD = "<password>"
$env:MATHHUB_TEACHER_USER = "teacher01"; $env:MATHHUB_TEACHER_PASSWORD = "<password>"
$env:MATHHUB_ADMIN_USER = "admin"; $env:MATHHUB_ADMIN_PASSWORD = "<password>"
npm run test:e2e
```

The suite falls back to the system Edge channel when the bundled browser is unavailable, and reports `SKIP` for roles without credentials instead of passing silently. See [frontend/e2e/README.md](frontend/e2e/README.md).

Component and unit tests use Vitest + `@vue/test-utils` under jsdom:

```powershell
cd frontend
npm run test:unit
```

```powershell
cd backend
mvn spring-boot:run
```

The API listens on `http://localhost:8080`; its health endpoint is `/api/v1/health`. Configure `DATABASE_URL`, `DATABASE_USERNAME`, and `DATABASE_PASSWORD` when connecting to MySQL. The initial migration is for a fresh development database; back up and review any existing database before applying migrations to it.

Teacher accounts can create courses from the teacher workspace, then upload PDF/PPTX/DOCX resources (up to 50 MB by default). Files are stored under `backend/var/uploads` when the API runs from `backend`; configure `UPLOAD_STORAGE_PATH` and `UPLOAD_MAX_FILE_BYTES` to change this. The local upload directory is ignored by Git.

The internal AI service can be started with `docker compose up -d --build ai-service` after setting a long random `AI_INTERNAL_KEY`, installing Ollama on the host, and pulling the models configured by `OLLAMA_EMBED_MODEL` (default `nomic-embed-text`) and `OLLAMA_CHAT_MODEL` (default `qwen2.5:7b`). Set the same `AI_INTERNAL_KEY` and `AI_SERVICE_URL=http://localhost:8000` in the Spring Boot process environment; Spring does not load `.env` automatically. The AI container is bound to host loopback only; internal endpoints require `X-MathHub-Internal-Key`. See [AI service instructions](ai-service/README.md) and dependency license sources in `ai-service/THIRD_PARTY_NOTICES.md`.

The AI container uses Python 3.12. To run parser locator tests locally, create a Python virtual environment in `ai-service`, install `requirements-parser.txt`, then run `python -m unittest discover -s tests` from that directory. OCR for scanned PDFs and speaker-note extraction are not included.

For a fresh development database, set one-time administrator bootstrap values in the backend process environment before startup. Use a unique password with at least 12 characters; do not commit it:

```powershell
$env:AUTH_BOOTSTRAP_ADMIN_ENABLED = 'true'
$env:AUTH_BOOTSTRAP_ADMIN_USERNAME = 'admin'
$env:AUTH_BOOTSTRAP_ADMIN_PASSWORD = '<choose-a-unique-password>'
mvn spring-boot:run
```

The bootstrap only creates the account when that username does not already exist. The browser API uses an HTTP-only session cookie and CSRF token; Vite proxies `/api` to port 8080 during development.

## Continuous integration

`.github/workflows/ci.yml` runs on pushes and pull requests to `phase-2-identity-auth` and `main`:

- **Backend tests** — JDK 21 with Maven cache, `mvn -B test` (all 216 controller/service tests are database-free and mock external services, including the analysis module).
- **Frontend unit tests + build** — Node 22 with npm cache, `npm ci`, `npm run test:unit` (59 Vitest cases, including the analysis page, run history, and preview dialog), then `npm run build`; the `dist` bundle is uploaded as an artifact.
- **AI service tests** — Python 3.12, parser + analysis dependencies, `python -m unittest discover -s tests -v` (53 tests); plus a parser-only venv step that imports `app.main` and runs the suite with numeric tests skipped, guarding the lazy-import boundary.
- **E2E smoke (optional)** — only runs when the repository variable `MATHHUB_E2E_URL` is set to a reachable environment; provide `MATHHUB_STUDENT_*`, `MATHHUB_TEACHER_*` and `MATHHUB_ADMIN_*` secrets. Without those credentials the suite marks role-specific cases as `SKIP` instead of passing silently.

The workflow needs neither MySQL nor Ollama. Run the full interaction suite locally against a running stack as described in [frontend/e2e/README.md](frontend/e2e/README.md).

## Deployment

A production-style single-machine stack is defined in `docker-compose.prod.yml`. Only the Nginx web service publishes a port (`${WEB_PORT:-8081}`) and it proxies `/api` to Spring Boot; MySQL, the AI service, and the backend stay on the internal Docker network. See [docs/Deployment.md](docs/Deployment.md) for build/run/backup/restore, [docs/Acceptance-Checklist.md](docs/Acceptance-Checklist.md) for the verification record, and [docs/examples/nginx-https.conf.example](docs/examples/nginx-https.conf.example) for the HTTPS reverse-proxy sample.

Backups use [scripts/backup.ps1](scripts/backup.ps1), [scripts/restore.ps1](scripts/restore.ps1), [scripts/daily-backup.ps1](scripts/daily-backup.ps1), [scripts/prune-backups.ps1](scripts/prune-backups.ps1) and [scripts/register-backup-task.ps1](scripts/register-backup-task.ps1). Container logs rotate through Docker's `json-file` driver (20 MB × 5), and Nginx writes access/error logs to stdout. `node scripts/load-test.mjs --url <url> --requests 600 --concurrency 30` reproduces the concurrency baseline.

## Reuse research

- [zj-rrissh/ai-knowledge-base](https://github.com/zj-rrissh/ai-knowledge-base): closest match to the proposed Vue 3 + Spring Boot + FastAPI boundary. Reuse its architectural lessons and inspect license/code before adopting components.
- [upupmake/general-rag-system](https://github.com/upupmake/general-rag-system): an Apache-2.0 Vue/Spring/FastAPI RAG project with documented service boundaries; useful in the later AI phase.
- [sohaggain/pdf-rag-knowledge-assistant](https://github.com/sohaggain/pdf-rag-knowledge-assistant): useful page-level citation model for the later document ingestion phase.
- [obra/superpowers](https://github.com/obra/superpowers): development workflow skills covering design exploration, implementation discipline and verification. This repository adopts the small-step, acceptance-criteria-first workflow in `AGENTS.md` rather than copying third-party agent instructions wholesale.
- [py-pdf/pypdf](https://github.com/py-pdf/pypdf): BSD-3-Clause PDF parsing, with one-based page locators.
- [python-openxml/python-docx](https://github.com/python-openxml/python-docx): MIT DOCX paragraph extraction.
- [scanny/python-pptx](https://github.com/scanny/python-pptx): MIT slide text extraction.
- [chroma-core/chroma](https://github.com/chroma-core/chroma): Apache-2.0 persistent vector collection selected for this single-machine stage.