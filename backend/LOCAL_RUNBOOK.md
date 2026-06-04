# LOCAL_RUNBOOK

## 1. Scope

This runbook documents reproducible local startup for the OCR MVP backend and Docker deployment path.

Target service:
- FastAPI backend with PaddleOCR-slim
- Prototype pages served by backend static routes

## 2. Preconditions

### 2.1 Docker / WSL2

Before Docker run, confirm:
1. Docker Desktop is installed
2. WSL2 is enabled and updated
3. Docker Engine is running

Quick checks:
```powershell
docker --version
docker compose version
.\wsl.exe --status
```

### 2.2 Project Path Note (Chinese directories)

If project path contains non-ASCII characters, always pass a fixed compose project name:

```powershell
docker compose -p electricity-bill ...
```

## 3. Start Commands

### 3.1 Local Python mode

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\start-local.cmd
```

### 3.2 Docker mode (recommended for server parity)

Run from project root:

```powershell
cd <project_root>
docker compose -p electricity-bill up --build
```

Stop:

```powershell
docker compose -p electricity-bill down
```

## 4. Runtime Verification

### 4.1 Health

- URL: `http://127.0.0.1:8790/api/v1/health`
- Expected: JSON response with `success=true`

### 4.2 Prototype Upload Page

- URL: `http://127.0.0.1:8790/prototype/upload.html`
- Expected: upload page renders and can submit images

### 4.3 Deep Health and Runtime Diag

Deep health (real OCR warm-up in subprocess):

```powershell
C:\Windows\System32\curl.exe -sS "http://127.0.0.1:8790/api/v1/health?deep=true"
```

Equivalent endpoint:

```powershell
C:\Windows\System32\curl.exe -sS "http://127.0.0.1:8790/api/v1/health/deep"
```

Container runtime diagnostics script:

```powershell
docker compose -p electricity-bill exec -T ocr_api python -m app.ocr_runtime_diag --pretty
```

Deep probe script (direct):

```powershell
docker compose -p electricity-bill exec -T ocr_api python -m app.runtime_probe --mode deep --pretty
```

## 5. Required Environment Variables

Use root `.env.example` as baseline:
- `OCR_CONF_THRESHOLD`
- `OCR_MAX_CONCURRENCY`
- `MAX_IMAGE_BYTES`
- `MAX_RESULT_STORE`
- `BACKEND_PORT`

Optional:
- `OCR_MOCK_TEXT` (debug only)
- `OCR_MODEL_MIRROR_DRIVE` (Windows non-ASCII home path workaround)
- `COMPOSE_PROJECT_NAME` (optional alternative to `-p`)

## 6. Common Errors and Fixes

### 6.1 `ImportError: libGL.so.1: cannot open shared object file`

Cause:
- Missing OpenCV runtime libraries in container.

Fix:
- Ensure `backend/Dockerfile` installs:
  - `libgl1`
  - `libglib2.0-0`
  - `libgomp1`
- Rebuild without cache:
```powershell
docker compose -p electricity-bill build --no-cache
docker compose -p electricity-bill up
```

### 6.2 `project name must not be empty`

Cause:
- Compose project name resolution failed.

Fix:
- Always run with explicit project name:
```powershell
docker compose -p electricity-bill up --build
```

### 6.3 Docker Engine not started / `_ping` 500

Cause:
- Docker Desktop engine or WSL backend is not ready.

Fix:
1. Start Docker Desktop
2. Wait until engine is fully running
3. Re-run compose commands
4. If still failing, restart WSL and Docker Desktop

### 6.4 Docker disk image location / `robocopy` / PATH issues

Symptoms:
- `wsl` / `curl` / `docker` command sometimes not found in shell
- Docker Desktop data migration to D drive partially succeeded
- `robocopy` command not found in non-standard shell PATH

Fix:
1. Prefer absolute binary paths when PATH is unstable:
   - `C:\Windows\System32\wsl.exe`
   - `C:\Windows\System32\curl.exe`
   - `C:\Windows\System32\robocopy.exe`
2. In Docker Desktop settings, set Disk image location to the D drive target path and apply restart.
3. Open a new Administrator PowerShell session after migration and verify:
```powershell
docker --version
docker compose version
.\wsl.exe --status
```
4. If old cache path still causes issues, fully stop Docker Desktop and rerun:
```powershell
docker compose -p electricity-bill down
.\wsl.exe --shutdown
```

## 7. Rebuild / Recovery Commands

```powershell
.\wsl.exe --shutdown
docker compose -p electricity-bill down
docker compose -p electricity-bill build --no-cache
docker compose -p electricity-bill up --build
```

## 8. Paddle Runtime Matrix (P1-011A)

Current stable baseline:

```powershell
docker compose -p electricity-bill build --no-cache --build-arg PADDLE_VERSION=3.1.1
docker compose -p electricity-bill up -d
```

Known unstable baseline (for diagnosis only):

```powershell
docker compose -p electricity-bill build --no-cache --build-arg PADDLE_VERSION=2.6.2
docker compose -p electricity-bill up -d
```

Official CPU source (if needed):

```powershell
docker compose -p electricity-bill build --no-cache `
  --build-arg PADDLE_VERSION=3.1.1 `
  --build-arg PADDLE_INSTALL_SOURCE=https://www.paddlepaddle.org.cn/whl/linux/mkl/avx/stable.html
docker compose -p electricity-bill up -d
```

Note:
- `paddlepaddle==2.5.2` is not available for `python:3.11-slim` and will fail during image build.
- `paddlepaddle==2.6.2` may trigger `SIGILL` in this Docker/WSL runtime; prefer `3.1.1`.
