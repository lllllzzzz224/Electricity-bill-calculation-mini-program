# MVP Closed Loop (FastAPI + PaddleOCR-slim)

## Goal

Run a stable cold-start loop on low hardware (2 vCPU / 2 GB):

1. Capture/select image
2. OCR parse power
3. Fallback to manual power input when parse fails
4. Calculate bill with landlord flat rate

## Endpoints

- `GET /api/v1/health`
- `POST /api/v1/prototype/estimate`
- `GET /api/v1/prototype/result/{request_id}`
- `POST /api/v1/billing/simple`

## Pages

- `/prototype/upload.html`
- `/prototype/processing.html`
- `/prototype/result.html`

## Deploy

```bash
docker compose up --build
```

Open:

```text
http://localhost:8787/prototype/upload.html
```

## Notes

- OCR engine: `PaddleOCR-slim` only.
- Fallback trigger: no regex power hit OR confidence `< 0.70`.
- Manual power range is strictly `100-5000W`.
- Optional local debug: set `OCR_MOCK_TEXT="Rated Power 1200W"` to bypass OCR runtime.

