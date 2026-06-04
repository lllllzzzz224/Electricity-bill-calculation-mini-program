# Local Smoke Checklist

## Purpose

Minimal manual checks for local product runtime (no OCR rule expansion).

## Checklist

1. Start backend:
`.\backend\start-local.cmd`
2. Open `http://127.0.0.1:8790/prototype/upload.html`.
3. Upload one test image and submit.
4. Verify result page loads and shows status/algorithm path.
5. If auto recognition fails, click `手动兜底计算`, input power, and confirm bill renders.
6. Click `重新上传图片` and verify it returns to upload page.
7. Open `http://127.0.0.1:8790/api/v1/health` and verify `success=true`.

## Pass Criteria

- Backend can start locally.
- Upload -> processing -> result path is reachable.
- Manual fallback path can finish a bill calculation.
