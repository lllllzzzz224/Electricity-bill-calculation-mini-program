# AI Electricity Cost Diagnosis Assistant

## Project Overview
This project is an AI-powered electricity cost diagnosis assistant for renters.  
It combines OCR extraction, device-specific billing rules, and LLM Agent insights to help users understand why electricity bills are high and what actions to take next.

Core principle: billing numbers are calculated by deterministic backend rules, while the LLM layer focuses on explanation and decision support.

## Key Features
1. Photo/upload based OCR for appliance labels.
2. Device-specific billing calculation (air conditioner, refrigerator, washing machine, water heater, generic power devices).
3. Device ledger dashboard with a hard limit of 5 devices.
4. Agent insight cards for risk and optimization suggestions.
5. Provider abstraction for Mock / Xiaomi / DeepSeek.
6. Docker deep health check for OCR runtime validation.

## Architecture Diagram
```mermaid
flowchart LR
  A["Frontend"] --> B["FastAPI"]
  B --> C["OCR Pipeline"]
  C --> D["Device Rules Engine"]
  D --> E["Device Ledger"]
  E --> F["LLM Agent"]
  F --> A
```

## Tech Stack
- Frontend: HTML prototype (current), planned Next.js/React dashboard
- Backend: Python, FastAPI
- OCR: PaddleOCR, OpenCV
- Agent: LLM API with provider abstraction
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
- `GET /api/v1/health`
- `GET /api/v1/health?deep=true`

## Local Development
1. Create virtual environment:
   - `cd backend`
   - `python -m venv .venv`
2. Install dependencies:
   - `.\.venv\Scripts\pip install -r requirements.txt`
3. Run backend:
   - `.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8790 --workers 1`
4. Open prototype upload page:
   - `http://127.0.0.1:8790/prototype/upload.html`

## Docker Deployment
1. Start services:
   - `docker compose -p electricity-bill up --build`
2. Health check:
   - `http://127.0.0.1:8790/api/v1/health`
3. Deep health check:
   - `http://127.0.0.1:8790/api/v1/health?deep=true`
4. Stop services:
   - `docker compose -p electricity-bill down`

## LLM Agent Design
1. The LLM does not calculate bills.
2. Deterministic backend rules calculate bill, energy, and power paths.
3. The LLM only explains structured ledger/rule outputs and generates actionable suggestions.
4. If provider or output validation fails, the system falls back to rule insights.

## OCR Runtime Troubleshooting
During Docker/WSL runtime validation, PaddleOCR previously triggered `SIGILL` on first inference in some environments.

Key findings and fixes:
1. Regular startup health checks were not sufficient.
2. Added deep health check with OCR warm-up in isolated probe flow.
3. Added OCR runtime diagnostics (Python/Paddle/PaddleOCR/OpenCV/CPU flags).
4. Added Paddle version matrix controls for conservative CPU compatibility.
5. Validated stable Docker runtime with container restart count = `0`.

## Testing
- pytest coverage includes:
  - device routing
  - device ledger
  - agent fallback behavior
  - camera upload contract
  - runtime health/deep health behaviors
- Current local regression status: `52 passed`

## Roadmap
1. Next.js dashboard shell and production-grade frontend flow.
2. Lightweight RAG advisor expansion.
3. Cloud deployment hardening and observability.
4. Mobile mini-program / App shell integration.
5. OCR dataset quality improvement and iterative accuracy tuning.
