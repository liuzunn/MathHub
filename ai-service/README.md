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

Except health, endpoints require `X-MathHub-Internal-Key`. Do not publish this service to the Internet. The key is service authentication, not a substitute for Spring's object-level authorization.

Supported inputs are PDF, DOCX and PPTX. Locators are one-based PDF pages, DOCX paragraphs/table rows, and PPTX slide numbers. Scanned PDFs, OCR, speaker notes, and malformed/encrypted documents are not supported in this phase. Maximum upload defaults to 50 MiB. Embedding/retrieval requires Ollama and the configured model; parser-only tests do not require either.

## Parser tests

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-parser.txt
.\.venv\Scripts\python -m unittest discover -s tests -v
```

Full service dependencies are in `requirements.txt`. Upstream licenses are tracked in `THIRD_PARTY_NOTICES.md`.
