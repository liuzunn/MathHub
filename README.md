# MathHub

MathHub is a graduation project for mathematical modeling courses and competitions. Product scope and acceptance criteria are in [the implementation document](docs/MathHub-实施文档.md); development rules are in [AGENTS.md](AGENTS.md).

## Current phase

Phase 1: product skeleton and portal home. The portal uses Vue 3, TypeScript and Vite. The business API skeleton uses Spring Boot and exposes `GET /api/v1/health`. AI integration is intentionally a later phase.

The portal design tokens and motion rules live in `frontend/src/design-system/`; the first home-page pass uses a restrained animated mesh hero, reduced-motion support, a searchable/filterable tool strip, and a shared `ToolIcon` component. Tool marks come from `simple-icons`; see `frontend/src/assets/tool-logos/README.md` for source and trademark notes. Course, competition, and graph cards are explicitly labeled as examples until real API data is connected. Authentication and the AI workspace remain planned features in this phase.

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

## Reuse research

- [zj-rrissh/ai-knowledge-base](https://github.com/zj-rrissh/ai-knowledge-base): closest match to the proposed Vue 3 + Spring Boot + FastAPI boundary. Reuse its architectural lessons and inspect license/code before adopting components.
- [upupmake/general-rag-system](https://github.com/upupmake/general-rag-system): an Apache-2.0 Vue/Spring/FastAPI RAG project with documented service boundaries; useful in the later AI phase.
- [sohaggain/pdf-rag-knowledge-assistant](https://github.com/sohaggain/pdf-rag-knowledge-assistant): useful page-level citation model for the later document ingestion phase.
- [obra/superpowers](https://github.com/obra/superpowers): development workflow skills covering design exploration, implementation discipline and verification. This repository adopts the small-step, acceptance-criteria-first workflow in `AGENTS.md` rather than copying third-party agent instructions wholesale.
