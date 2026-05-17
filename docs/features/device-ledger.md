# Feature: Device Ledger (P1-013)

## Scope
- Add lightweight backend "device ledger" capability for dashboard data source.
- Keep MVP local-only: in-memory storage, no DB, no login, no LLM.
- Keep existing OCR and device algorithms unchanged.

## Constraints
- Runtime target: `2 cores / 2GB RAM`.
- Ledger limit: at most `5` devices.
- If adding the 6th device, return `LEDGER_LIMIT_EXCEEDED`.

## Data Model
`DeviceLedgerItem`:
- `id: string`
- `name: string`
- `device_type: string`
- `detected_device_type?: string`
- `custom_device_name?: string`
- `source: "ocr" | "manual"`
- `monthly_kwh?: number`
- `monthly_yuan?: number`
- `bill?: { min_yuan, default_yuan, max_yuan }`
- `energy?: { min_kwh, default_kwh, max_kwh }`
- `power_w?: number`
- `confidence?: number`
- `algorithm_path?: string`
- `risk_level: "low" | "medium" | "high" | "unknown"`
- `risk_reason?: string`
- `device_mismatch_warning?: string`
- `created_at: string`
- `updated_at: string`
- `raw_estimate_request_id?: string`

## API
1. `GET /api/v1/ledger/devices`
- Returns:
```json
{
  "success": true,
  "devices": [],
  "summary": {
    "device_count": 0,
    "max_devices": 5,
    "total_monthly_kwh": 0.0,
    "total_monthly_yuan": 0.0,
    "highest_cost_device_id": null,
    "highest_cost_ratio": 0.0,
    "has_low_confidence_items": false
  }
}
```

2. `POST /api/v1/ledger/devices`
- `estimate_result` mode:
```json
{
  "estimate_result": {
    "request_id": "ocr-xxxx",
    "name": "客厅空调"
  }
}
```
- `manual` mode:
```json
{
  "manual": {
    "name": "租房电热毯",
    "device_type": "CUSTOM",
    "monthly_kwh": 18.5,
    "monthly_yuan": 27.8,
    "power_w": 350,
    "hours_per_day": 3,
    "days": 30,
    "landlord_rate_yuan_per_kwh": 1.5
  }
}
```

3. `PATCH /api/v1/ledger/devices/{device_id}`
- Updatable fields:
`name`, `hours_per_day`, `days`, `landlord_rate_yuan_per_kwh`, `cycles`.
- Recompute bill/energy when enough fields are present.

4. `DELETE /api/v1/ledger/devices/{device_id}`
- Delete single ledger item.

5. `DELETE /api/v1/ledger/devices`
- Clear all ledger items.

## Error Codes
- `LEDGER_LIMIT_EXCEEDED`
- `LEDGER_ITEM_NOT_FOUND`
- `LEDGER_SOURCE_NOT_FOUND`
- `LEDGER_INVALID_INPUT`
- `LEDGER_EMPTY_RESULT`

## Risk Level Rules (dashboard hint only)
- `unknown`: missing `monthly_yuan` OR confidence below OCR threshold.
- `high`: `monthly_yuan >= 150` OR cost ratio `>= 50%`.
- `medium`: `monthly_yuan >= 50`.
- `low`: `monthly_yuan < 50`.

## Acceptance
Run from project root:
```powershell
.\backend\.venv\Scripts\python -m pytest backend\tests -q
```
