# Backend Runtime

## Local Python Run

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\start-local.cmd
```

## Docker Run (WSL2)

Prerequisites:
- Docker Desktop installed
- WSL2 enabled and updated
- Docker Engine is running

Important for Chinese path projects:
- Always set compose project name explicitly:
`docker compose -p electricity-bill ...`

Start:
```powershell
cd <project_root>
docker compose -p electricity-bill up --build
```

Stop:
```powershell
docker compose -p electricity-bill down
```

## Verify Runtime

- Health API: `http://127.0.0.1:8790/api/v1/health`
- Prototype upload page: `http://127.0.0.1:8790/prototype/upload.html`

## Common Errors

1. `ImportError: libGL.so.1: cannot open shared object file`
- Cause: Missing OpenCV runtime libs in container.
- Fix: In `backend/Dockerfile` install `libgl1`, `libglib2.0-0`, `libgomp1`, then rebuild with `--no-cache`.

2. `project name must not be empty`
- Cause: Compose project name resolution fails (often with non-ASCII path or shell env issue).
- Fix: Use `docker compose -p electricity-bill ...` explicitly.

3. `Docker Desktop is unable to start` or Engine `_ping` 500
- Cause: Docker Engine/WSL backend not ready.
- Fix: Start Docker Desktop first, ensure WSL2 and virtualization are enabled, then retry.

## References

- Runbook: `backend/LOCAL_RUNBOOK.md`
- Local backend validation report: `docs/features/local-backend-validation.md`
