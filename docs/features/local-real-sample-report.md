# Local Real Sample OCR Validation (P1-010B)

- Total samples: **25**
- Auto success rate: **60.00%**
- Fallback rate: **52.00%**
- Needs user input rate: **0.00%**
- Device mismatch rate: **0.00%**
- Avg elapsed: **1143.37 ms**
- P95 elapsed: **1931.39 ms**
- HTTP 500 count: **0**

## Sample Quota Gaps
- AIR_CONDITIONER_INVERTER: required 10, got 6, missing 4
- REFRIGERATOR: required 5, got 3, missing 2
- WASHING_MACHINE: required 3, got 0, missing 3
- ELECTRIC_WATER_HEATER: required 3, got 0, missing 3

## Validation Focus
- AC algorithm path distribution: `{'algorithm2': 3, 'algorithm1': 3}`
- Refrigerator kWh/24h check: `{'total_fridge_samples': 3, 'non_null_default_kwh': 3}`
- Washing machine needs_user_input check: `{'total_washer_samples': 0, 'needs_user_input_count': 0}`

## Cloud Release Gate
- Blocker: **YES**

## Record File
- Full per-sample records in `docs/features/local-real-sample-report.json`