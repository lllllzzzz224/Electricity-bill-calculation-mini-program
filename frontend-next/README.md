# frontend-next

Next.js + React + TypeScript dashboard shell for the existing FastAPI backend.

## Constraints
- No backend rewrite
- No OCR algorithm changes
- No Agent provider changes
- Frontend only calls FastAPI APIs
- Frontend does **not** call any LLM API directly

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

## Run (with FastAPI)

Terminal A (FastAPI):

```powershell
cd backend
$env:LLM_PROVIDER="mock"
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8790 --workers 1
```

Terminal B (Next.js):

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
- `/result/[requestId]` result details + save to ledger
- `/ledger` ledger dashboard + agent cards

## APIs used
- `POST /api/v1/prototype/estimate`
- `GET /api/v1/prototype/result/{request_id}`
- `GET /api/v1/ledger/devices`
- `POST /api/v1/ledger/devices`
- `DELETE /api/v1/ledger/devices/{device_id}`
- `DELETE /api/v1/ledger/devices`
- `POST /api/v1/agent/insights`
