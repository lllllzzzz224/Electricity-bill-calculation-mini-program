# AI Electricity Cost Diagnosis Assistant for Renters

## Project Overview
This repository delivers an end-to-end AI electricity cost diagnosis workflow for rental scenarios:
1. OCR extracts appliance label fields from photos/uploads.
2. A deterministic multi-device rules engine calculates monthly energy and bill.
3. Device Ledger aggregates household devices and risk levels.
4. LLM Agent explains results and gives operational suggestions.
5. Lightweight RAG adds evidence-backed advice from curated markdown knowledge.

The core design is production-pragmatic for low-resource deployment (`2C2G`): deterministic billing stays on backend rules; LLM is advisory only.

## Key Features
1. FastAPI OCR backend (`PaddleOCR + OpenCV`) with upload/camera contract.
2. Device-specific billing rules (AC, refrigerator, washing machine, water heater, generic power devices).
3. Device Ledger dashboard with strict `max 5 devices`.
4. Next.js dashboard (`frontend-next`) with Agentic UI cards.
5. Lightweight RAG Advice API with retrieved evidence contexts.
6. Provider abstraction for `mock / xiaomi / deepseek`.
7. Docker deep health check for OCR runtime reliability.

## System Architecture
```mermaid
flowchart LR
  A["Next.js / HTML Frontend"] --> B["FastAPI API Layer"]
  B --> C["OCR Pipeline (PaddleOCR + OpenCV)"]
  C --> D["Device Rules Engine"]
  D --> E["Device Ledger"]
  E --> F["LLM Agent + Lightweight RAG"]
  F --> A
```

## API Flow
```mermaid
sequenceDiagram
  participant U as User
  participant FE as Frontend
  participant API as FastAPI
  participant OCR as OCR Pipeline
  participant RULE as Rules Engine
  participant LEDGER as Device Ledger
  participant AGENT as LLM Agent/RAG

  U->>FE: Upload appliance label photo
  FE->>API: POST /api/v1/prototype/estimate
  API->>OCR: Extract text/fields
  OCR->>RULE: Structured candidates
  RULE->>API: Deterministic bill result
  API->>FE: request_id + bill/energy/result
  FE->>API: POST /api/v1/ledger/devices
  FE->>API: POST /api/v1/agent/insights or /api/v1/rag/advice
  API->>AGENT: Structured data + contexts
  AGENT->>FE: Insight cards / evidence-based advice
```

## Tech Stack
- Frontend: Next.js (dashboard), React, TypeScript, legacy HTML prototype
- Backend: Python, FastAPI
- OCR: PaddleOCR, OpenCV
- Agent: LLM API provider abstraction (`mock/xiaomi/deepseek`)
- RAG: lightweight markdown KB + keyword retriever (no vector DB in v1)
- DevOps: Docker, Docker Compose
- Testing: pytest

## API Overview
- `POST /api/v1/prototype/estimate`
- `GET /api/v1/prototype/result/{request_id}`
- `GET /api/v1/ledger/devices`
- `POST /api/v1/ledger/devices`
- `PATCH /api/v1/ledger/devices/{device_id}`
- `DELETE /api/v1/ledger/devices/{device_id}`
- `DELETE /api/v1/ledger/devices`
- `POST /api/v1/agent/insights`
- `POST /api/v1/rag/advice`
- `GET /api/v1/health`
- `GET /api/v1/health?deep=true`

## Screenshots
Placeholders (replace with real captures before public release):
1. `docs/screenshots/upload-page.png`
2. `docs/screenshots/result-page.png`
3. `docs/screenshots/ledger-dashboard.png`
4. `docs/screenshots/agent-cards.png`
5. `docs/screenshots/rag-evidence-panel.png`

Example markdown usage:
```markdown
![Upload Page](docs/screenshots/upload-page.png)
```

## Local Development
### Backend
1. `cd backend`
2. `python -m venv .venv`
3. `.\.venv\Scripts\pip install -r requirements.txt`
4. `.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8790 --workers 1`
5. Open: `http://127.0.0.1:8790/prototype/upload.html`

### Frontend (Next.js Dashboard)
1. `cd frontend-next`
2. `npm install`
3. `npm run dev`
4. Open: `http://127.0.0.1:3000`

## Docker Deployment
1. Start:
   - `docker compose -p electricity-bill up --build`
2. Health:
   - `http://127.0.0.1:8790/api/v1/health`
3. Deep health:
   - `http://127.0.0.1:8790/api/v1/health?deep=true`
4. Stop:
   - `docker compose -p electricity-bill down`

## LLM Agent Design
1. LLM **does not** calculate electricity bills.
2. Deterministic backend rules produce bill/energy outputs.
3. LLM explains structured outputs and provides action-oriented suggestions.
4. Provider failures fallback to rule insights.
5. API keys are backend-only environment variables (never exposed to frontend).

## Lightweight RAG Design (v1)
1. Knowledge source: markdown files under `backend/knowledge/`.
2. Retriever: heading/paragraph chunks + keyword scoring + top-k contexts.
3. Response includes `retrieved_contexts` for evidence visibility.
4. No vector DB and no LangChain in v1, by design for low-resource runtime.

## OCR Runtime Troubleshooting (Docker/WSL)
Historical issue:
1. PaddleOCR could trigger `SIGILL` at first inference in some Docker/WSL environments.

Mitigation implemented:
1. Regular health check was not enough.
2. Added deep health check with OCR warm-up/probe.
3. Added runtime diagnostics and Paddle version matrix controls.
4. Validated stable runtime with container restart count `0`.

## Testing
- pytest covers:
  - OCR/device routing
  - ledger APIs
  - LLM agent fallback
  - camera upload contract
  - runtime health/deep health
  - lightweight RAG advice
- Current local status: `52 passed`

## Current Status
Implemented and verified:
1. FastAPI OCR backend
2. Multi-device deterministic rules engine
3. Device Ledger
4. LLM Agent Advisor
5. Lightweight RAG Advice
6. Next.js Dashboard + Agent cards + RAG evidence panel
7. Docker deep health reliability path

## Known Limitation
1. Renter dispute intent retrieval is not fully stable yet in all prompt phrasings.
2. This is tracked as `P1-024` (RAG retrieval tuning) and does not block the main billing flow.

## Roadmap
1. P1-024: RAG retrieval tuning for renter dispute intent stability.
2. Cloud deployment hardening and observability.
3. Mobile mini-program / App shell integration.
4. OCR dataset expansion and robustness tuning.
