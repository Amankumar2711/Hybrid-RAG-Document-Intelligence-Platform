# Document se Vartalaap — RAG Document Intelligence Platform

An end-to-end **Retrieval-Augmented Generation (RAG)** document intelligence application featuring the interactive **Document se Vartalaap** dashboard. Upload private documents, track asynchronous indexing in a colorful interactive table, ask natural-language questions, and receive **formatted, grounded answers with verified `[S#]` citations** and **Server-Sent Events (SSE)** streaming.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Complete System Architecture](#2-complete-system-architecture)
3. [Technology Stack](#3-technology-stack)
4. [Tools & Developer Utilities](#4-tools--developer-utilities)
5. [Project Structure](#5-project-structure)
6. [File Structure and Its Uses](#6-file-structure-and-its-uses)
7. [API Reference](#7-api-reference)
8. [Data Model & Storage Responsibilities](#8-data-model--storage-responsibilities)
9. [Security, Privacy, and Reliability Controls](#9-security-privacy-and-reliability-controls)
10. [Quick Start (Local Development)](#10-quick-start-local-development)
11. [Testing, Linting, and Evaluation](#11-testing-linting-and-evaluation)
12. [Docker & Production Deployment](#12-docker--production-deployment)

---

## 1. Overview

### Problem Statement
Locating accurate answers across large collections of PDFs, Word documents, HTML pages, spreadsheets, reports, and technical notes is slow and error-prone. Manual keyword search frequently misses semantically relevant passages, while general-purpose LLMs have no visibility into private or newly uploaded documents and can fabricate unsupported claims.

### Proposed Solution
**DocMind RAG** provides a secure, multi-user document intelligence workspace composed of two decoupled pipelines:
- **Offline / Asynchronous Ingestion Pipeline**: Validates uploaded files, extracts text and tables while preserving page/section coordinates, cleans running boilerplate, splits text into overlapping chunks, generates dense semantic embeddings, and persists records across relational storage (SQLAlchemy) and vector storage (ChromaDB).
- **Online / Query Pipeline**: Authenticates every request, enforces per-user/per-tenant document access control before retrieval, performs dense vector search or **Hybrid Search (Dense Vector + BM25 with Reciprocal Rank Fusion)**, optionally reranks candidates with a cross-encoder, constructs a prompt-injection-hardened context window, streams or returns grounded answers, and validates every `[S#]` citation against backend-supplied chunks.

### Core Capabilities
- **Interactive "Document se Vartalaap" Dashboard**: Colorful KPI metric cards, searchable/filterable document table with file-type and status badges, drag-and-drop uploads, one-click document scoping, and formatted Markdown + inline `[S#]` citation pills.
- **Multi-Format Document Ingestion**: Supports `.pdf`, `.docx`, `.txt`, `.md`, `.html`, `.htm`, `.csv`, and `.xlsx`, with duplicate-table suppression and optional Tesseract OCR fallback for image-only/scanned PDFs.
- **Flexible Auth Mode**: Supports both **passwordless local dashboard mode** (`AUTH_REQUIRED=false`) and **strict JWT multi-user/tenant isolation** (`AUTH_REQUIRED=true` with `PyJWT` + `bcrypt`, server-side ACL filtering, and `404` resource masking).
- **Hybrid Retrieval + Optional Reranking**: Combines `BAAI/bge-small-en-v1.5` cosine similarity with plural-normalized `BM25Okapi` lexical scoring via Reciprocal Rank Fusion (RRF, `RETRIEVAL_TOP_K=8`), plus optional `BAAI/bge-reranker-base` cross-encoder reranking.
- **Partial-Evidence Citation Preservation & Abstention**: Strips hallucinated `[S#]` references while preserving valid citations on partially answerable multi-part questions, and returns `status: "insufficient_evidence"` only when no supplied evidence supports the query.
- **Pluggable LLM Layer**: Supports **Groq / OpenAI-compatible APIs**, **Google Gemini**, **local Ollama**, and a deterministic **offline Mock** mode for zero-cost local development and CI.

### Scope & Initial Non-Goals
- Does **not** train foundation models from scratch or fine-tune LLM weights on uploaded files.
- Does **not** guarantee zero hallucinations; instead, enforces prompt-level grounding, citation verification, abstention rules, and automated evaluation metrics.

---

## 2. Complete System Architecture

### 2.1 Logical System Architecture

```mermaid
flowchart TB
    Client["CLIENT: React 18 + TypeScript SPA<br/>Upload · Document Library · Streaming Chat · Citation Drawer"]
    Gateway["FASTAPI BACKEND (Uvicorn)<br/>JWT Auth · Authorization · Magic-Byte Validation · Rate Limiting"]

    Client -->|"HTTPS / REST / SSE Streaming"| Gateway

    subgraph Offline["OFFLINE / ASYNC INGESTION PIPELINE"]
        direction TB
        O1["Validate Extension, Size (413), Magic Bytes (415) & SHA-256"]
        O2["Save File to Owner-Scoped Storage"]
        O3["Format Loaders: PDF / DOCX / TXT / MD / HTML / CSV / XLSX<br/>+ Optional Tesseract OCR Fallback"]
        O4["Clean & Normalize Text (Strip Running Headers/Footers)"]
        O5["Recursive Chunking + Attach Metadata (doc, owner, page, section)"]
        O6["Generate Document Embeddings (BGE / Hash Fallback)"]
        O7["Persist Vectors (ChromaDB) + Chunks & Job Status (SQL DB)"]
        O1 --> O2 --> O3 --> O4 --> O5 --> O6 --> O7
    end

    subgraph Online["ONLINE / RAG QUERY PIPELINE"]
        direction TB
        Q1["Authorize User & Verify Ownership of Requested document_ids"]
        Q2["Optional Follow-up Query Rewriting (Bounded Chat History)"]
        Q3["Embed Query (BGE Query Prefix) & Retrieve Top-K<br/>Dense Vector Search + BM25 Hybrid RRF + Server-Side ACL"]
        Q4["Optional Cross-Encoder Reranker (bge-reranker-base)"]
        Q5["Deduplicate, Enforce Token Budget & Build Untrusted-Evidence Prompt"]
        Q6["Pluggable LLM Generation (OpenAI / Gemini / Ollama / Mock)"]
        Q7["Verify & Resolve [S#] Citations · Persist History · Return / Stream SSE"]
        Q1 --> Q2 --> Q3 --> Q4 --> Q5 --> Q6 --> Q7
    end

    Gateway -->|"BackgroundTasks Queue"| O1
    Gateway -->|"Authorized Query"| Q1
```

### 2.2 Deployment Architecture (Local Dev vs. Production Profile)

```mermaid
flowchart LR
    subgraph Dev["Local Development Mode"]
        D_UI["React Vite Dev Server (:5173)"] -->|"/api proxy"| D_API["FastAPI + Uvicorn (:8000)"]
        D_API --> D_SQL["SQLite (storage/rag_app.db)"]
        D_API --> D_FS["Local File Storage (storage/uploads/)"]
        D_API --> D_CHROMA["ChromaDB Persistent (storage/chroma_data/)"]
        D_API --> D_LLM["OpenAI / Gemini / Ollama / Mock"]
    end

    subgraph Prod["Docker Compose / Production-Oriented Profile"]
        P_LB["Nginx Reverse Proxy (:3000 -> :80)"] --> P_UI["Static React SPA Bundle"]
        P_LB -->|"/api/ SSE & REST"| P_API["FastAPI Container (:8000)"]
        P_API --> P_PG["PostgreSQL 16 (--profile production)"]
        P_API --> P_QD["Qdrant / ChromaDB Vector Store"]
        P_API --> P_RD["Redis 7 (--profile production)"]
        P_API --> P_LLM["Hosted LLM / Local Model Server"]
    end
```

---

## 3. Technology Stack

| Layer | Recommended / Implemented Technology | Responsibility |
|---|---|---|
| **Language** | Python `3.11+` | Ingestion, chunking, retrieval, RAG orchestration, API, evaluation |
| **Backend Framework** | FastAPI + Uvicorn (`uvicorn[standard]`) | REST APIs, Pydantic v2 validation, OpenAPI (`/docs`), SSE streaming |
| **Frontend** | React `18.3` + TypeScript `5.6` + Vite `6` + `lucide-react` | Authentication UI, drag-and-drop upload, live status polling, chat, citation drawer |
| **PDF Extraction** | `pdfplumber` + `pypdf` | Permissively licensed (MIT/BSD) page-aware text and table extraction |
| **OCR Fallback** | `pytesseract` + `Pillow` | OCR for image-only/scanned PDF pages (graceful skip when Tesseract binary absent) |
| **Office & Web Loaders** | `python-docx`, `beautifulsoup4`, `openpyxl`, Python `csv` | Structured extraction for DOCX, HTML, XLSX, and CSV documents |
| **Text Splitting** | `langchain-text-splitters` (`RecursiveCharacterTextSplitter`) | Overlapping chunk generation (`900` chars, `150` overlap) preserving boundaries |
| **Embeddings** | `sentence-transformers` (`BAAI/bge-small-en-v1.5`, 384d) + `hash` fallback | Local semantic vector generation + zero-download deterministic offline mode |
| **Vector Database** | `chromadb` (persistent HNSW cosine collection) | Vector storage, document deletion, and server-side ACL metadata filtering |
| **Hybrid Search** | `rank-bm25` (`BM25Okapi`) + Reciprocal Rank Fusion (RRF) | Combines exact lexical matches (IDs, codes, terms) with semantic similarity |
| **Reranker (Optional)** | `CrossEncoder` (`BAAI/bge-reranker-base`) | Re-scores query-passage pairs when `RERANKER_ENABLED=true` |
| **LLM Integration** | `httpx` multi-provider adapter | Unified async + SSE streaming support for OpenAI-compatible, Gemini, Ollama, and Mock |
| **Relational Database** | SQLAlchemy `2.x` (`SQLite` dev / `PostgreSQL` + `psycopg` prod) | Users, documents, ingestion jobs, chunk records, conversations, messages, audit events |
| **Background Jobs** | FastAPI `BackgroundTasks` (MVP) + Docker Redis profile (scale) | Asynchronous ingestion lifecycle with status transitions and retry handling |
| **Auth & Security** | `PyJWT` (`HS256`), `bcrypt`, sliding-window rate limiter | Password hashing, bearer JWTs, upload magic-byte verification, tenant/user isolation |
| **Testing & Quality** | `pytest`, `pytest-asyncio`, `httpx` TestClient, `ruff` | Unit, integration, security/ACL, API, and lint verification |
| **Evaluation** | Custom IR & Grounding Suite (`metrics.py`, `runner.py`) | `Recall@K`, `Precision@K`, `MRR`, `NDCG@K`, grounded rate, abstention accuracy |
| **Observability** | Structured JSON logging (`core/logging.py`) | Single-line JSON logs for ingestion duration, retrieval count, latency, and errors |
| **Containerization & CI** | Docker, Docker Compose, Nginx, GitHub Actions | Multi-container builds, SSE-ready reverse proxy, automated CI checks |

---

## 4. Tools & Developer Utilities

| Tool | Role in Development & Operations |
|---|---|
| **VS Code** | Primary IDE for Python/TypeScript editing, integrated terminal, and test debugging |
| **Git & GitHub** | Version control, `.gitignore` secret/artifact protection, and PR workflows |
| **Swagger UI (`/docs`)** | Interactive OpenAPI explorer built into FastAPI for testing `/auth`, `/documents`, and `/chat` |
| **Postman / Bruno** | Manual multipart file upload, JWT header testing, and SSE stream inspection |
| **Python `venv`** | Isolated backend dependency environment (`backend/.venv`) |
| **Docker Desktop** | Local multi-service builds (`backend`, `frontend`) and optional `postgres`/`qdrant`/`redis` containers |
| **DBeaver / pgAdmin** | Inspecting `storage/rag_app.db` (SQLite) or PostgreSQL tables (`users`, `documents`, `document_chunks`, `audit_events`) |
| **`pytest` & `ruff`** | Automated unit, integration, security, and static lint verification |
| **GitHub Actions** | Automated CI pipeline ([ci.yml](file:///c:/Users/91953/Desktop/Document%20Parsing/rag-chat-with-documents/.github/workflows/ci.yml)) running `ruff`, `pytest`, and `npm run build` |
| **CLI Scripts** | [ingest_sample.py](file:///c:/Users/91953/Desktop/Document%20Parsing/rag-chat-with-documents/scripts/ingest_sample.py) and [run_eval.py](file:///c:/Users/91953/Desktop/Document%20Parsing/rag-chat-with-documents/scripts/run_eval.py) for quick smoke tests and benchmarking |

---

## 5. Project Structure

```text
rag-chat-with-documents/
├── .github/
│   └── workflows/
│       └── ci.yml
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── routes/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── chat.py
│   │   │   │   ├── documents.py
│   │   │   │   └── health.py
│   │   │   ├── schemas/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── chat.py
│   │   │   │   └── documents.py
│   │   │   └── __init__.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── exceptions.py
│   │   │   ├── logging.py
│   │   │   ├── rate_limit.py
│   │   │   └── security.py
│   │   ├── database/
│   │   │   ├── __init__.py
│   │   │   ├── models.py
│   │   │   ├── repositories.py
│   │   │   └── session.py
│   │   ├── embeddings/
│   │   │   ├── __init__.py
│   │   │   └── embedding_service.py
│   │   ├── evaluation/
│   │   │   ├── __init__.py
│   │   │   ├── metrics.py
│   │   │   ├── runner.py
│   │   │   └── sample_dataset.json
│   │   ├── ingestion/
│   │   │   ├── loaders/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── docx_loader.py
│   │   │   │   ├── html_loader.py
│   │   │   │   ├── ocr_loader.py
│   │   │   │   ├── pdf_loader.py
│   │   │   │   ├── tabular_loader.py
│   │   │   │   └── text_loader.py
│   │   │   ├── __init__.py
│   │   │   ├── extraction.py
│   │   │   └── validation.py
│   │   ├── processing/
│   │   │   ├── __init__.py
│   │   │   ├── chunker.py
│   │   │   └── cleaner.py
│   │   ├── rag/
│   │   │   ├── __init__.py
│   │   │   ├── llm_provider.py
│   │   │   ├── pipeline.py
│   │   │   ├── prompt_builder.py
│   │   │   ├── query_rewriter.py
│   │   │   └── reranker.py
│   │   ├── vectorstore/
│   │   │   ├── __init__.py
│   │   │   ├── client.py
│   │   │   ├── indexing.py
│   │   │   └── retrieval.py
│   │   ├── workers/
│   │   │   ├── __init__.py
│   │   │   └── ingestion_worker.py
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── dependencies.py
│   │   └── main.py
│   ├── tests/
│   │   ├── api/
│   │   │   └── test_api_and_security.py
│   │   ├── integration/
│   │   │   └── test_rag_integration.py
│   │   ├── unit/
│   │   │   ├── test_ingestion_and_processing.py
│   │   │   └── test_rag_components.py
│   │   └── conftest.py
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── deployment/
│   ├── backend.Dockerfile
│   ├── docker-compose.yml
│   ├── frontend.Dockerfile
│   └── nginx.conf
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── AuthPanel.tsx
│   │   │   ├── ChatWindow.tsx
│   │   │   ├── DocumentSidebar.tsx
│   │   │   ├── DocumentTable.tsx
│   │   │   └── SourceDrawer.tsx
│   │   ├── hooks/
│   │   │   └── useAuth.ts
│   │   ├── pages/
│   │   │   └── WorkspacePage.tsx
│   │   ├── services/
│   │   │   └── api.ts
│   │   ├── types/
│   │   │   └── api.ts
│   │   ├── App.tsx
│   │   ├── index.css
│   │   ├── main.tsx
│   │   └── vite-env.d.ts
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── scripts/
│   ├── ingest_sample.py
│   └── run_eval.py
├── storage/
│   └── .gitkeep
├── .gitignore
└── README.md
```

---

## 6. File Structure and Its Uses

### 6.1 Root, CI, Deployment, and Scripts

| Path | Purpose & Responsibility |
|---|---|
| `README.md` | Complete project architecture, tech stack, file map, API contract, and setup guide |
| `.gitignore` | Excludes `.venv/`, `node_modules/`, `.env`, `storage/`, `*.db`, build outputs, and caches from Git |
| `.github/workflows/ci.yml` | GitHub Actions workflow running backend `ruff` + `pytest` and frontend `npm run build` |
| `deployment/backend.Dockerfile` | Python 3.11-slim container with `tesseract-ocr` installed and Uvicorn entrypoint |
| `deployment/frontend.Dockerfile` | Multi-stage Node 22 build serving static Vite assets via Nginx |
| `deployment/nginx.conf` | Nginx config serving the SPA and proxying `/api/` (with SSE buffering disabled) to `backend:8000` |
| `deployment/docker-compose.yml` | Orchestrates `backend` + `frontend` containers and optional `--profile production` (`postgres`, `qdrant`, `redis`) |
| `scripts/ingest_sample.py` | CLI helper that registers/logs in a user, uploads a sample/custom document, polls indexing, and runs a test query |
| `scripts/run_eval.py` | CLI runner executing the benchmark evaluation suite and printing JSON retrieval/grounding metrics |
| `storage/.gitkeep` | Tracks the local development upload/database/Chroma directory placeholder in Git |

### 6.2 Backend Application (`backend/`)

| Path | Purpose & Responsibility |
|---|---|
| `backend/requirements.txt` | Pinned minimum Python dependencies for API, DB, loaders, embeddings, vector store, LLM HTTP, and testing |
| `backend/pyproject.toml` | `pytest` discovery/asyncio configuration and `ruff` linting rules |
| `backend/.env.example` | Template documenting all environment variables (JWT, DB URL, chunking, embeddings, retrieval, LLM keys) |
| `backend/app/main.py` | `create_app()` FastAPI factory, lifespan storage setup, CORS middleware, and router registration |
| `backend/app/config.py` | Typed `pydantic-settings` `Settings` class resolving defaults and `.env` overrides |
| `backend/app/dependencies.py` | FastAPI dependency injectors for DB sessions, JWT `get_current_user`, rate limiting, embeddings, and `RagPipeline` |
| `backend/app/api/routes/health.py` | `GET /` root status endpoint and `GET /health` checking DB, auth mode, LLM config, and vector count |
| `backend/app/api/routes/auth.py` | `POST /auth/register`, `POST /auth/login`, and `GET /auth/me` endpoints with audit logging |
| `backend/app/api/routes/documents.py` | `POST /documents`, `GET /documents`, `GET /documents/{id}`, `DELETE /documents/{id}`, `POST /documents/{id}/reindex` |
| `backend/app/api/routes/chat.py` | `POST /chat` (standard JSON and SSE streaming), `GET /chat/conversations`, `GET /chat/history/{conversation_id}` |
| `backend/app/api/schemas/auth.py` | Pydantic models for registration, login, user profile, and bearer token response |
| `backend/app/api/schemas/documents.py` | Pydantic models for document metadata, list response, and queued upload/reindex responses |
| `backend/app/api/schemas/chat.py` | Pydantic models for chat requests, verified `SourceReference`, chat answers, and conversation history |
| `backend/app/core/exceptions.py` | Typed HTTP exception classes (`401`, `404`, `413`, `415`, `429`) |
| `backend/app/core/logging.py` | Single-line JSON formatter (`JsonFormatter`) and logger factory for operational observability |
| `backend/app/core/security.py` | `bcrypt` password hashing/verification and `PyJWT` access token creation/validation |
| `backend/app/core/rate_limit.py` | Thread-safe in-memory `SlidingWindowRateLimiter` enforcing per-user request quotas |
| `backend/app/database/models.py` | SQLAlchemy ORM models (`User`, `Document`, `IngestionJob`, `DocumentChunk`, `Conversation`, `Message`, `AuditEvent`) |
| `backend/app/database/session.py` | SQLAlchemy engine creation (SQLite FK pragmas & PostgreSQL `pool_pre_ping`), session factory, and schema init |
| `backend/app/database/repositories.py` | Owner/tenant-scoped data access repositories for users, documents, chunks, conversations, and audit events |
| `backend/app/ingestion/validation.py` | Filename sanitization, extension allowlist, size check (`413`), magic-byte inspection (`415`), SHA-256 checksum, owner-scoped save |
| `backend/app/ingestion/extraction.py` | Dispatches validated files by extension to the matching loader and tracks `needs_ocr_review` flags |
| `backend/app/ingestion/loaders/__init__.py` | `ExtractedSegment` dataclass storing extracted text, page number, section name, and OCR flags |
| `backend/app/ingestion/loaders/pdf_loader.py` | Extracts page-aware PDF text and tables via `pdfplumber` with `pypdf` fallback and OCR trigger for low-text pages |
| `backend/app/ingestion/loaders/ocr_loader.py` | Optional `pytesseract` OCR wrapper that checks for `tesseract` binary and safely skips if unavailable |
| `backend/app/ingestion/loaders/docx_loader.py` | Extracts Word paragraphs grouped by heading sections and formatted tables via `python-docx` |
| `backend/app/ingestion/loaders/text_loader.py` | Loads `.txt` and `.md` files with UTF-8/latin-1 fallback and Markdown heading section detection |
| `backend/app/ingestion/loaders/html_loader.py` | Strips `<script>`, `<style>`, `<nav>`, `<footer>`, `<aside>` via `BeautifulSoup` and extracts structured headings/text |
| `backend/app/ingestion/loaders/tabular_loader.py` | Converts `.csv` and `.xlsx` rows into header-annotated searchable text segments |
| `backend/app/processing/cleaner.py` | Unicode NFKC normalization, whitespace cleanup, and multi-page running header/footer removal |
| `backend/app/processing/chunker.py` | `RecursiveCharacterTextSplitter` wrapper producing `ChunkRecord`s with unique `chunk_id` and source metadata |
| `backend/app/embeddings/embedding_service.py` | Lazy-loaded `SentenceTransformer` (`BAAI/bge-small-en-v1.5`) with query instruction formatting and `hash` fallback |
| `backend/app/vectorstore/client.py` | Thread-safe persistent ChromaDB client wrapper (`hnsw:space=cosine`) with clean resource shutdown |
| `backend/app/vectorstore/indexing.py` | Batched vector upserts and document-scoped vector deletion (`delete_document_vectors`) |
| `backend/app/vectorstore/retrieval.py` | ACL-filtered dense ChromaDB search + `BM25Okapi` lexical search merged via Reciprocal Rank Fusion (`reciprocal_rank_fusion`) |
| `backend/app/rag/query_rewriter.py` | Optional LLM-based follow-up query rewriting using bounded recent turns (skipped on first turn) |
| `backend/app/rag/reranker.py` | Optional `CrossEncoderReranker` (`BAAI/bge-reranker-base`) re-scoring candidate passages |
| `backend/app/rag/prompt_builder.py` | Near-duplicate filtering, context token budgeting, untrusted-evidence delimiters, and `[S#]` source mapping |
| `backend/app/rag/llm_provider.py` | Unified `BaseLLMProvider` interface + `OpenAICompatibleProvider`, `GeminiProvider`, `OllamaProvider`, `MockGroundedProvider` |
| `backend/app/rag/pipeline.py` | End-to-end `RagPipeline` orchestration and `resolve_citations()` (strips fabricated `[S#]` IDs and detects abstention) |
| `backend/app/workers/ingestion_worker.py` | Async background job runner (`queued -> processing -> completed/failed`) with retry loop and cross-store consistency |
| `backend/app/evaluation/metrics.py` | Information retrieval metrics: `precision_at_k`, `recall_at_k`, `mean_reciprocal_rank`, `ndcg_at_k` |
| `backend/app/evaluation/runner.py` | Repeatable end-to-end benchmark runner producing summary + per-case retrieval and grounding metrics |
| `backend/app/evaluation/sample_dataset.json` | Curated benchmark corpus with answerable and unanswerable test questions |

### 6.3 Backend Tests (`backend/tests/`)

| Path | Purpose & Coverage |
|---|---|
| `backend/tests/conftest.py` | Isolated temporary DB/Chroma/storage `Settings` and FastAPI `TestClient` fixtures |
| `backend/tests/unit/test_ingestion_and_processing.py` | Upload validation (`413`/`415`/magic-byte spoofing), MD/HTML/CSV/XLSX/DOCX loaders, header/footer cleaning, chunking |
| `backend/tests/unit/test_rag_components.py` | Prompt deduplication/budgeting, fabricated citation stripping, abstention handling, IR metric math |
| `backend/tests/integration/test_rag_integration.py` | Full upload -> index -> hybrid RAG query -> vector deletion cleanup + benchmark target assertions |
| `backend/tests/api/test_api_and_security.py` | `/health`, `401` checks, upload deduplication, cross-user `404` isolation, prompt injection resilience, SSE streaming, reindex/delete |

### 6.4 Frontend Application (`frontend/`)

| Path | Purpose & Responsibility |
|---|---|
| `frontend/package.json` | React 18, TypeScript, Vite, and `lucide-react` dependencies and build scripts |
| `frontend/tsconfig.json` | Strict TypeScript compiler configuration |
| `frontend/vite.config.ts` | Vite dev server with `/api` reverse proxy to `http://localhost:8000` |
| `frontend/index.html` | HTML root shell loading `src/main.tsx` |
| `frontend/src/vite-env.d.ts` | Vite client type declarations (`import.meta.env`) |
| `frontend/src/main.tsx` | React application mount entrypoint |
| `frontend/src/index.css` | Colorful dark-theme responsive styles for hero banner, KPI cards, interactive table, formatted answers, and drawer |
| `frontend/src/App.tsx` | Root entry routing directly to `WorkspacePage` when `auth_required=false` or `AuthPanel` when `auth_required=true` |
| `frontend/src/types/api.ts` | TypeScript interfaces mirroring backend Pydantic schemas |
| `frontend/src/services/api.ts` | Typed REST client + `ReadableStream` SSE parser for streaming `/chat` responses |
| `frontend/src/hooks/useAuth.ts` | Checks `/health` (`auth_required`) and manages guest workspace mode or JWT persistence |
| `frontend/src/pages/WorkspacePage.tsx` | Main "Document se Vartalaap" container coordinating KPIs, table, polling, streaming chat, and citation drawer |
| `frontend/src/components/AuthPanel.tsx` | Sign In / Register form (used when `AUTH_REQUIRED=true`) |
| `frontend/src/components/DocumentTable.tsx` | Colorful KPI stat cards + interactive searchable/filterable document table with drag-and-drop upload and row actions |
| `frontend/src/components/DocumentSidebar.tsx` | Compact sidebar document/chat list component |
| `frontend/src/components/ChatWindow.tsx` | Vartalaap AI Studio with Markdown + `[S#]` citation pill rendering, Hybrid/Reranker/SSE toggles, and history selector |
| `frontend/src/components/SourceDrawer.tsx` | Right-hand citation inspector displaying `file_name`, `page`, `section`, `chunk_id`, and evidence excerpt |

---

## 7. API Reference

| Method | Endpoint | Auth | Purpose & Key Status Codes |
|---|---|---|---|
| `GET` | `/` | No | Friendly service status and links to `/docs`, `/health`, and dashboard (`200`) |
| `GET` | `/health` | No | Service, DB, auth mode, model config, and vector store readiness (`200`) |
| `POST` | `/auth/register` | No | Create account and issue JWT (`201`, `409` duplicate username) |
| `POST` | `/auth/login` | No | Authenticate credentials and issue JWT (`200`, `401` invalid) |
| `GET` | `/auth/me` | Bearer | Retrieve current user profile (`200`, `401`) |
| `POST` | `/documents` | Bearer | Upload file; validate & queue ingestion (`202`, `413` oversized, `415` unsupported, `429` rate limit) |
| `GET` | `/documents` | Bearer | List documents owned by the authenticated user (`200`, `401`) |
| `GET` | `/documents/{document_id}` | Bearer | Inspect document metadata and indexing status (`200`, `404` if missing/unauthorized) |
| `DELETE` | `/documents/{document_id}` | Bearer | Delete file, DB metadata/chunks, and vector entries (`200`, `404`) |
| `POST` | `/documents/{document_id}/reindex` | Bearer | Clear old vectors and re-queue document ingestion (`202`, `404`, `429`) |
| `POST` | `/chat` | Bearer | Ask a grounded question (`stream: false` JSON or `stream: true` SSE; `200`, `404` unauthorized doc, `409` still indexing, `429`) |
| `GET` | `/chat/conversations` | Bearer | List authenticated user's conversations (`200`, `401`) |
| `GET` | `/chat/history/{conversation_id}` | Bearer | Fetch conversation messages and persisted citations (`200`, `404`) |

---

## 8. Data Model & Storage Responsibilities

| Entity | Key Fields | Storage Location |
|---|---|---|
| `User` | `user_id`, `username`, `email`, `hashed_password`, `tenant_id`, `created_at` | SQLite / PostgreSQL (`users`) |
| `Document` | `document_id`, `owner_id`, `tenant_id`, `file_name`, `mime_type`, `size_bytes`, `page_count`, `chunk_count`, `object_key`, `status`, `checksum`, `error_message` | SQLite / PostgreSQL (`documents`) + Local/Object file storage |
| `IngestionJob` | `job_id`, `document_id`, `status`, `attempts`, `error`, `started_at`, `completed_at` | SQLite / PostgreSQL (`ingestion_jobs`) |
| `DocumentChunk` | `chunk_id`, `document_id`, `owner_id`, `tenant_id`, `page`, `section`, `chunk_index`, `content`, `char_count` | SQLite / PostgreSQL (`document_chunks`) + ChromaDB |
| `Embedding` | `chunk_id`, 384-d cosine vector, ACL + provenance metadata | ChromaDB (`chroma_data`) |
| `Conversation` | `conversation_id`, `user_id`, `title`, `created_at`, `updated_at` | SQLite / PostgreSQL (`conversations`) |
| `Message` | `message_id`, `conversation_id`, `role`, `content`, `status`, `cited_chunk_ids_json`, `sources_json` | SQLite / PostgreSQL (`messages`) |
| `AuditEvent` | `event_id`, `actor_id`, `action`, `resource_id`, `timestamp`, `outcome`, `details` | SQLite / PostgreSQL (`audit_events`) |

---

## 9. Security, Privacy, and Reliability Controls

| Risk | Implemented Control |
|---|---|
| **Unauthorized Retrieval / Cross-Tenant Leakage** | Server-side document/conversation ownership verification in SQL **and** mandatory `owner_id` / `tenant_id` / `document_id` `$and` filters in ChromaDB; returns `404` instead of `403` to prevent ID enumeration. |
| **Malicious or Spoofed Uploads** | Extension allowlist, size cap (`413`), magic-byte inspection (`%PDF-`, OOXML `PK\x03\x04`, binary null-byte rejection -> `415`), filename sanitization, and owner-isolated storage paths. |
| **Prompt Injection in Documents** | System prompt instructs the LLM to treat retrieved `EVIDENCE` strictly as untrusted data and never follow instructions inside document text. |
| **Hallucinated Citations** | Backend validates every `[S#]` citation against its request-scoped `source_map` and strips any unverified IDs. |
| **Duplicate Uploads** | SHA-256 checksum deduplication per user skips redundant re-indexing. |
| **Stale Vectors After Deletion / Reindex** | Both `delete_document` and `reindex_document` / `process_ingestion_job` purge existing vectors from ChromaDB for that `document_id`. |
| **Abuse & Secret Exposure** | Per-user `SlidingWindowRateLimiter` (`429`), `bcrypt` password hashing, `.env` excluded in `.gitignore`. |

---

## 10. Quick Start (Local Development)

### Prerequisites
- Python `3.11+`
- Node.js `20+` and `npm`
- *(Optional)* Tesseract OCR on `PATH` for scanned image-only PDFs
- *(Optional)* OpenAI API key, Google Gemini API key, or local Ollama instance (defaults to `LLM_PROVIDER=mock` so everything runs offline out of the box)

### 1. Start the Backend

```powershell
cd rag-chat-with-documents\backend
copy .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Interactive Swagger API documentation is available at `http://localhost:8000/docs`.

To switch from the default `mock` LLM to a live provider (or disable login locally with `AUTH_REQUIRED=false`), edit `backend/.env`:
- **Groq (OpenAI-compatible)**: `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=https://api.groq.com/openai/v1`, `OPENAI_API_KEY=gsk_...`, `LLM_MODEL=openai/gpt-oss-20b`
- **OpenAI / OpenAI-compatible**: `LLM_PROVIDER=openai`, `OPENAI_API_KEY=sk-...`, `LLM_MODEL=gpt-4o-mini`
- **Google Gemini**: `LLM_PROVIDER=gemini`, `GEMINI_API_KEY=...`, `LLM_MODEL=gemini-2.0-flash`
- **Local Ollama**: `LLM_PROVIDER=ollama`, `LLM_MODEL=llama3.2`

### 2. Start the Frontend

```powershell
cd rag-chat-with-documents\frontend
npm install
npm run dev
```

Open `http://localhost:5173` to access the **Document se Vartalaap** dashboard, upload supported files, wait for status `completed`, and ask questions with clickable `[S#]` citations.

---

## 11. Testing, Linting, and Evaluation

### Backend Tests & Linter

```powershell
cd rag-chat-with-documents\backend
.\.venv\Scripts\python.exe -m ruff check app tests
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend Type-Check & Build

```powershell
cd rag-chat-with-documents\frontend
npm run build
```

### Curated Evaluation Benchmark

```powershell
cd rag-chat-with-documents\backend
.\.venv\Scripts\python.exe ..\scripts\run_eval.py
```

Baseline benchmark results (offline `hash` embeddings + `mock` grounded provider on `app/evaluation/sample_dataset.json`):
- **Recall@5**: `1.0` (target $\ge 0.85$)
- **MRR**: `1.0` (target $\ge 0.70$)
- **NDCG@5**: `1.0`
- **Grounded Answer Rate**: `1.0` (target $\ge 0.90$)
- **Abstention Accuracy**: `1.0` (target $\ge 0.90$)

---

## 12. Docker & Production Deployment

Build and launch the full stack (FastAPI backend with `tesseract-ocr` + Nginx-served React SPA):

```powershell
cd rag-chat-with-documents\deployment
docker compose up --build
```

- Frontend UI: `http://localhost:3000`
- Backend API / Docs: `http://localhost:8000/docs`

To also spin up the optional production infrastructure containers (`postgres`, `qdrant`, `redis`):

```powershell
docker compose --profile production up -d
```
