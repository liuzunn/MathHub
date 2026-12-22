# MathHub AI document service

Internal service for document parsing, provenance-preserving chunks, Ollama embeddings, and a persistent Chroma vector collection. It does not authenticate students, determine course permissions, or generate chat answers. Spring must determine the allowed resource IDs before calling retrieval.

## Run

1. Copy `.env.example` to `.env` at the repository root and set `AI_INTERNAL_KEY` to a unique random secret. Never commit `.env`.
2. Install Ollama on the host and pull both configured models (defaults: `ollama pull nomic-embed-text` and `ollama pull qwen2.5:7b`).
3. From the repository root run `docker compose up -d --build ai-service`.

The AI service is bound to host loopback only (`127.0.0.1:8000`), not a public interface. Chroma data is stored in the `mathhub-ai-data` volume. The service container reaches host Ollama at `host.docker.internal:11434` by default.

## Internal endpoints

- `GET /internal/health`: process health; does not require the internal key.
- `POST /internal/parse?resource_id={id}`: multipart `file`; returns extracted chunks with `resource_id`, `locator_type`, `locator_value`, `content_hash`, and text. Each chunk stays within one source locator.
- `POST /internal/index`: JSON `{ "chunks": [...] }`; embeds each chunk through Ollama and upserts it into Chroma.
- `POST /internal/retrieve`: JSON `{ "query": "...", "allowed_resource_ids": [1,2], "limit": 5 }`; returns only IDs included by the trusted caller in the filter.
- `POST /internal/generate`: JSON `{ "question": "...", "contexts": [...] }`; asks the configured Ollama chat model to answer only from retrieved context and returns an explicit refusal when context is empty.
- `DELETE /internal/resources/{id}`: removes indexed chunks when a resource is withdrawn/deleted.
- `POST /internal/analysis/profile`: multipart `file` + `options` (JSON string); returns `{status,schema_version,source,warnings,dataset}` for a CSV/XLSX dataset.
- `POST /internal/analysis/run`: multipart `file` + `options` (JSON string; accepts the Spring `{mode,goal,variables,typeOverrides,options}` envelope); returns the POC result document (`results[]` with tables/statistics/conclusion/warnings, plus `dataset/plan/summary/report/reproducibility`). When Ollama is available it appends top-level `interpretation/interpretation_error/model`: the interpretation is generated only from aggregated results and is rejected if it contains numbers that are not in the source payload. Failures keep HTTP 200 and leave the statistics untouched. Set `AI_ANALYSIS_INTERPRET=0` to disable interpretation; Ollama endpoint/model are configured by `OLLAMA_BASE_URL`/`OLLAMA_CHAT_MODEL`, and the request timeout is 90 s so the first call can load the model.
- `POST /internal/analysis/report`: JSON `{"document": <result document>}`; renders the stored result into DOCX bytes (no LLM call, works while Ollama is offline). If the document contains a non-empty `interpretation`, an "AI 解读（仅供参考，需人工核对）" section is inserted before the conclusion; statistics/tables stay unchanged.
- `GET /internal/analysis/methods`: method catalog used by the UI.

Except health, endpoints require `X-MathHub-Internal-Key`. Do not publish this service to the Internet. The key is service authentication, not a substitute for Spring's object-level authorization.

Supported inputs for document parsing are PDF, DOCX and PPTX; the analysis endpoints accept CSV and XLSX. Locators are one-based PDF pages, DOCX paragraphs/table rows, and PPTX slide numbers. Scanned PDFs, OCR, speaker notes, and malformed/encrypted documents are not supported in this phase. Maximum document upload defaults to 50 MiB; analysis upload defaults to 20 MiB (`AI_ANALYSIS_MAX_BYTES`). Embedding/retrieval requires Ollama and the configured model; the analysis engine and report rendering do not, so statistics still work with Ollama offline.

## Tests

Full service dependencies (parser + analysis) are in `requirements.txt`:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:AI_INTERNAL_KEY = "test-key"
.\.venv\Scripts\python -m unittest discover -s tests -v
```

Parser-only environment: analysis tests use an import guard and are skipped when numpy/pandas are absent; the parser tests and the lazy-import check still run.

```powershell
.\.venv-parser\Scripts\python -m pip install -r requirements-parser.txt
$env:AI_INTERNAL_KEY = "test-key"
.\.venv-parser\Scripts\python -m unittest discover -s tests -v
```

Upstream licenses are tracked in `THIRD_PARTY_NOTICES.md`.
