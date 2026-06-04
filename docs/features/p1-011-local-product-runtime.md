# P1-011 Local Product Runtime

## Scope

Focus on local product runtime stability:
- no new OCR model
- no OCR main-chain changes
- no aggressive real-sample auto-recognition expansion

## Delivered

1. Backend one-command startup:
- `.\backend\start-local.cmd`

2. Runtime docs:
- `README.md` (root)
- `backend/README.md`
- `backend/LOCAL_RUNBOOK.md`
- `docs/features/local-smoke-checklist.md`

3. Local env template:
- `.env.example`

4. Docker local alignment:
- `docker-compose.yml` updated for local `8790` mapping
- `backend/Dockerfile` default port set to `8790`

5. Frontend runtime UX hardening:
- `backend/static/upload.html`
- `backend/static/processing.html`
- `backend/static/result.html`
- clearer user-facing errors
- result page adds explicit `重新上传图片` and `手动兜底计算` entries

## Validation

- `.\backend\.venv\Scripts\python -m pytest backend\tests -q` -> `18 passed`
- local startup command confirmed (service starts on `127.0.0.1:8790`)
- `/prototype/upload.html` accessible
- upload -> result path reachable
- manual fallback path available

## Notes

- Docker CLI was not available in this environment, so compose was validated by config review and runtime documentation path.
