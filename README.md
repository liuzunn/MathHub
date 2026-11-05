# MathHub

MathHub is a graduation project for mathematical modeling courses and competitions. Product scope and acceptance criteria are in [the implementation document](docs/MathHub-实施文档.md); development rules are in [AGENTS.md](AGENTS.md).

## Current phase

Phase 5: AI document service. Phase 2 added identity and course authorization, phase 3 added read-only catalogs, and phase 4 added teacher course/resource management. This phase adds an internal FastAPI parser with source locators, chunking, Ollama embeddings, and Chroma indexing/retrieval; chat generation remains a later phase.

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

Teacher accounts can create courses from the teacher workspace, then upload PDF/PPTX/DOCX resources (up to 50 MB by default). Files are stored under `backend/var/uploads` when the API runs from `backend`; configure `UPLOAD_STORAGE_PATH` and `UPLOAD_MAX_FILE_BYTES` to change this. The local upload directory is ignored by Git.

The internal AI service can be started with `docker compose up -d --build ai-service` after setting a long random `AI_INTERNAL_KEY`, installing Ollama on the host, and pulling the model configured by `OLLAMA_EMBED_MODEL` (default `nomic-embed-text`). The AI container is not published to the host; internal endpoints require `X-MathHub-Internal-Key`. It parses files into page/paragraph/table-row/slide-located chunks and supports Ollama embeddings with a persistent Chroma index. Spring authorization integration and chat generation are later work. See [AI service instructions](ai-service/README.md) and dependency license sources in `ai-service/THIRD_PARTY_NOTICES.md`.

The AI container uses Python 3.12. To run parser locator tests locally, create a Python virtual environment in `ai-service`, install `requirements-parser.txt`, then run `python -m unittest discover -s tests` from that directory. OCR for scanned PDFs and speaker-note extraction are not included.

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
- [py-pdf/pypdf](https://github.com/py-pdf/pypdf): BSD-3-Clause PDF parsing, with one-based page locators.
- [python-openxml/python-docx](https://github.com/python-openxml/python-docx): MIT DOCX paragraph extraction.
- [scanny/python-pptx](https://github.com/scanny/python-pptx): MIT slide text extraction.
- [chroma-core/chroma](https://github.com/chroma-core/chroma): Apache-2.0 persistent vector collection selected for this single-machine stage.
