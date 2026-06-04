# Local Docker Validation (P1-011A)

## Time

- Date: 2026-05-15
- Scope: Docker OCR runtime stabilization and validation

## Runtime Fix Implemented

1. Added OCR runtime diagnostics script:
- `python -m app.ocr_runtime_diag --pretty`
- Prints Python/Paddle/PaddleOCR/OpenCV versions, CPU flags, base image info.

2. Added deep health:
- `GET /api/v1/health` now defaults to startup-only check.
- `GET /api/v1/health?deep=true` and `GET /api/v1/health/deep` run real OCR warm-up in a subprocess.
- Subprocess isolation prevents app process from being killed when OCR native runtime crashes.

3. Added conservative OCR runtime options (no business algorithm changes):
- `OCR_IR_OPTIM=0` (default in compose)
- `OCR_ENABLE_MKLDNN=0` (default in compose)
- `OCR_CPU_THREADS=1`

4. Added Paddle runtime matrix build args:
- `PADDLE_VERSION`
- `PADDLE_INSTALL_SOURCE` (optional official CPU source)

5. Docker default Paddle version set to:
- `paddlepaddle==3.1.1`

## Commands and Current Results

### 1) Compose config

Command:
```powershell
docker compose -p electricity-bill config
```

Result: PASS

### 2) Pytest regression

Command:
```powershell
.\backend\.venv\Scripts\python -m pytest backend\tests -q
```

Result: PASS (`35 passed`)

### 3) Local (non-Docker) deep health sanity

Command:
```powershell
python -m backend.app.runtime_probe --mode deep --pretty
```

Result: PASS (probe success, line_count=0 on synthetic image)

### 4) Docker compose up and image OCR E2E

Command:
```powershell
docker compose -p electricity-bill up --build -d
```

Result: PASS

## Root Cause Analysis (SIGILL)

Observed failure on baseline image:
- `FatalError: Illegal instruction`
- `SIGILL`
- Crash point in Paddle inference optimization pass (`SelfAttentionFusePass`)

Assessment:
1. `paddlepaddle==2.6.2` in this Docker/WSL runtime is unstable for current OCR model path.
2. OpenCV runtime libs are not the root cause (`libGL.so.1` issue already fixed).
3. SIGILL happens in Paddle inference pass layer, not API business logic.

Mitigation introduced in code:
- Disable aggressive IR/MKLDNN runtime optimizations by default in Docker env.
- Add deep health subprocess probe to detect this class of crash safely before production traffic.
- Make Paddle CPU wheel version switchable for matrix validation.
- Keep dependency lock stable when switching Paddle version (`--no-deps` on reinstall), avoiding NumPy 2.x breakage.

## Matrix Results

### A. Baseline (failed)
```powershell
docker compose -p electricity-bill build --no-cache --build-arg PADDLE_VERSION=2.6.2
docker compose -p electricity-bill up -d
```
Result:
- `/api/v1/health?deep=true` failed
- Real image upload returned `curl: (52) Empty reply from server`
- Logs contained `SIGILL` and container restart

### B. Stable candidate (passed)
```powershell
docker compose -p electricity-bill build --no-cache --build-arg PADDLE_VERSION=3.1.1
docker compose -p electricity-bill up -d
```
Result:
- `/api/v1/health` pass
- `/api/v1/health?deep=true` pass
- Real uploads for AC/Fridge/WaterHeater all returned JSON (no empty reply)
- `docker inspect electricity-ocr-api --format "{{.RestartCount}}"` => `0`
- No new `SIGILL` in container logs

### C. Official CPU source (if needed)
```powershell
docker compose -p electricity-bill build --no-cache `
  --build-arg PADDLE_VERSION=3.1.1 `
  --build-arg PADDLE_INSTALL_SOURCE=https://www.paddlepaddle.org.cn/whl/linux/mkl/avx/stable.html
docker compose -p electricity-bill up -d
```

Compatibility note:
- `paddlepaddle==2.5.2` has no matching wheel on `python:3.11-slim`, so that matrix entry is invalid for this runtime.

Validation endpoints:
- `http://127.0.0.1:8790/api/v1/health`
- `http://127.0.0.1:8790/api/v1/health?deep=true`
- `http://127.0.0.1:8790/prototype/upload.html`

## Common Issues (Confirmed)

1. `project name must not be empty`
- Use explicit `-p electricity-bill`.

2. `libGL.so.1 missing`
- Fixed via Dockerfile: `libgl1`, `libglib2.0-0`, `libgomp1`.

3. Docker Engine not running
- Docker Desktop engine must be started before compose commands.

4. Docker disk image location / robocopy / PATH issues
- Prefer absolute system command paths:
  - `C:\Windows\System32\wsl.exe`
  - `C:\Windows\System32\curl.exe`
  - `C:\Windows\System32\robocopy.exe`

## Gate Decision

- Code-level runtime fix: implemented.
- API contract and tests: passed.
- Full Docker OCR E2E: passed on local Docker Desktop + WSL2 runtime.
- Gate for P1-012: **allowed**.
