# MVP Features Snapshot

## Implemented in this branch

1. FastAPI single-service backend for prototype flow.
2. Single OCR engine policy (`PaddleOCR-slim` only).
3. OpenCV preprocessing pipeline:
- grayscale
- CLAHE
- denoise
- ROI crop (guide-box priority)
4. Power extraction strategy:
- `kW`
- `W`
- `V * A` when both appear in the same OCR text line
5. Fallback behavior:
- fallback required when no match or confidence `< 0.70`
- manual power input range enforced: `100-5000W`
6. Three-page prototype:
- upload page
- processing page
- result page (includes manual input modal)
7. Docker Compose deployment profile for low-resource server.

## Not in this MVP scope

- Tiered/TOU exact pricing
- Multi-engine OCR fallback (EasyOCR/Cloud OCR)
- Full nameplate structured extraction

