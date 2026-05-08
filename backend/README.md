# FastAPI OCR Prototype

## Local run (without Docker)

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8787 --workers 1
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8787 --workers 1
```

## Mock OCR mode

Set environment variable to bypass Paddle runtime:

```bash
export OCR_MOCK_TEXT="Rated Power 1200W"
```

PowerShell:

```powershell
$env:OCR_MOCK_TEXT="Rated Power 1200W"
```

