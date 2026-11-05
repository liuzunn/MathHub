# MathHub

MathHub is a graduation project for mathematical modeling courses and competitions. Product scope and acceptance criteria are in [the implementation document](docs/MathHub-实施文档.md); development rules are in [AGENTS.md](AGENTS.md).

## Current phase

Phase 4: resource management. Phase 2 added Spring Security session authentication and course-level access checks; phase 3 added read-only catalogs and seed data. This phase adds teacher course creation, local file upload, metadata, publish/withdraw, authorized downloads, and audit records. AI parsing and indexing remain later work.

The portal design tokens and motion rules live in `frontend/src/design-system/`; the home page uses a restrained animated mesh hero, reduced-motion support, a searchable/filterable tool strip, and a shared `ToolIcon` component. Tool marks come from `simple-icons`; see `frontend/src/assets/tool-logos/README.md` for source and trademark notes. Course, competition, and graph cards are explicitly labeled as examples until real API data is connected.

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

```powershell
cd backend
mvn spring-boot:run
```

The API listens on `http://localhost:8080`; its health endpoint is `/api/v1/health`. Configure `DATABASE_URL`, `DATABASE_USERNAME`, and `DATABASE_PASSWORD` when connecting to MySQL. The initial migration is for a fresh development database; back up and review any existing database before applying migrations to it.

Teacher accounts can create courses from the teacher workspace, then upload PDF/PPTX/DOCX resources (up to 50 MB by default). Files are stored under `backend/var/uploads` when the API runs from `backend`; configure `UPLOAD_STORAGE_PATH` and `UPLOAD_MAX_FILE_BYTES` to change this. The local upload directory is ignored by Git. Publishing marks the stored resource as available; document parsing/indexing is not part of this phase.

For a fresh development database, set one-time administrator bootstrap values in the backend process environment before startup. Use a unique password with at least 12 characters; do not commit it:

```powershell
$env:AUTH_BOOTSTRAP_ADMIN_ENABLED = 'true'
$env:AUTH_BOOTSTRAP_ADMIN_USERNAME = 'admin'
$env:AUTH_BOOTSTRAP_ADMIN_PASSWORD = '<choose-a-unique-password>'
mvn spring-boot:run
```

The bootstrap only creates the account when that username does not already exist. The browser API uses an HTTP-only session cookie and CSRF token; Vite proxies `/api` to port 8080 during development.

## Reuse research

- [zj-rrissh/ai-knowledge-base](https://github.com/zj-rrissh/ai-knowledge-base): closest match to the proposed Vue 3 + Spring Boot + FastAPI boundary. Reuse its architectural lessons and inspect license/code before adopting components.
- [upupmake/general-rag-system](https://github.com/upupmake/general-rag-system): an Apache-2.0 Vue/Spring/FastAPI RAG project with documented service boundaries; useful in the later AI phase.
- [sohaggain/pdf-rag-knowledge-assistant](https://github.com/sohaggain/pdf-rag-knowledge-assistant): useful page-level citation model for the later document ingestion phase.
- [obra/superpowers](https://github.com/obra/superpowers): development workflow skills covering design exploration, implementation discipline and verification. This repository adopts the small-step, acceptance-criteria-first workflow in `AGENTS.md` rather than copying third-party agent instructions wholesale.
