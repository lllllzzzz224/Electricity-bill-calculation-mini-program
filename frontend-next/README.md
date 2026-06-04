# frontend-next

Next.js + React + TypeScript dashboard shell for the existing FastAPI backend.

## Constraints
- No backend rewrite
- No OCR algorithm changes
- No Agent provider changes
- Frontend only calls FastAPI APIs
- Frontend does not call any LLM API directly

## Environment
Create `.env.local` from `.env.local.example`:

```bash
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8790
```

## Install

```bash
cd frontend-next
npm install
```

## Run With FastAPI

Terminal A:

```powershell
cd backend
$env:LLM_PROVIDER="mock"
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8790 --workers 1
```

Terminal B:

```powershell
cd frontend-next
npm run dev
```

Open:
- Next.js: `http://127.0.0.1:3000`
- FastAPI static prototype: `http://127.0.0.1:8790/prototype/upload.html`

## Routes
- `/` dashboard home
- `/upload` upload and estimate
- `/result/[requestId]` result details and save to ledger
- `/ledger` ledger dashboard and detective report

## APIs Used
- `POST /api/v1/prototype/estimate`
- `GET /api/v1/prototype/result/{request_id}`
- `GET /api/v1/ledger/devices`
- `POST /api/v1/ledger/devices`
- `DELETE /api/v1/ledger/devices/{device_id}`
- `DELETE /api/v1/ledger/devices`
- `POST /api/v1/agent/insights`
- `POST /api/v1/rag/advice`

## AI Presentation Layer (P1-024)
- No chatbox UI.
- No frontend LLM API call.
- `/ledger` shows a detective report:
1. Verdict
2. Cost killer
3. Evidence
4. Next actions
5. Tenant script with copy button
6. Confidence note
7. RAG references
8. Folded debug info for provider and fallback state
- RAG trigger strategy:
1. Empty ledger -> no RAG call
2. Prefer `risk_level=high` device
3. Else use `highest_cost_device`
4. No matched contexts -> show fallback hint
5. RAG failure -> report remains usable

## Manual Validation (P1-024)
1. `npm run dev` starts on `http://127.0.0.1:3000`
2. Open `/ledger` with at least one device in ledger
3. Confirm the detective report renders verdict, cost killer, evidence, next actions, tenant script, confidence note, and references
4. For high-cost AC, confirm references can include `inverter-ac-saving-tips.md`
5. If contexts are empty, confirm the fallback hint is shown
6. Confirm there is no chatbox UI
7. Confirm frontend code does not contain provider secret names or key values
8. Stop backend `/api/v1/rag/advice` temporarily: the page should not crash, only show a soft error
