# P1-019 AC Algorithm2 Candidate Fix

## Scope
- Branch: `feat/P1-019-ac-algorithm2-candidate-fix`
- Goal: minimal fix for AC `algorithm2` candidate selection only.
- Non-goals:
1. No OCR engine changes.
2. No frontend changes.
3. No Agent changes.

## Implemented Rules
1. Input-power hard exclusion:
- Condition:
  - `template_type == fixed_gb12021_3`
  - `input_power_w.value == cooling_capacity_w.value`
  - `input_power_w.method == label_rule`
- Action:
  - Exclude current `input_power_w`.
  - Add risk flag `input_equals_cooling_capacity`.
  - Record in `excluded_input_candidates`.

2. Fallback input-power refill:
- Trigger: after the hard exclusion.
- Candidate window:
  - field = `input_power_w`
  - value in `500~1500W`
  - score >= `(excluded_input_score - 0.12)` and `>= 0.55`
  - not semantic-conflicting with cooling-capacity text
- Action:
  - Switch to best fallback candidate.
  - Record `input_candidate_switch_reason`.
  - If none found: return `NEEDS_USER_INPUT` (manual confirmation path).

3. Text semantic conflict guard:
- For `input_power_w`, if `source_text` contains any of:
  - `制冷量`
  - `冷量`
  - `额定制冷量`
  - `cooling`
- Treat as conflicting candidate for main input-power usage.

4. EER/APF abnormal guard (fixed template):
- If selected `eer_or_apf > 6` and there exists a decimal candidate in `[2.0, 5.5]`,
- Prefer that decimal candidate.
- Prevents cases like `750 -> 7.50` from dominating.

5. Observability/debug trace additions:
- `input_binding_risk_flags`
- `input_candidate_switch_reason`
- `excluded_input_candidates`

## Validation
## Pytest
- Command:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- Result: `46 passed`

## Replay Sweep
- Report:
`backend/_cache/screen_reports/ac_algorithm2_screen_all_p1019.json`
- Total samples: `25`
- `algorithm2` samples: `10`

Key outcomes:
1. `屏幕截图 2026-05-11 191158.png`
- Before: `power_w=1121.25`, input misused as `2600`.
- After: `power_w=323.44`, risk flags show conflict handling.

2. `微信图片_20260510161100_80_42.jpg`
- Before: `power_w=573.06`, input misused as `2600`.
- After: `NEEDS_USER_INPUT` (no safe fallback), no forced cooling-capacity-as-input path.

3. Low-risk algorithm2 cases remain stable:
- Example: `d3029266a00fe879ae33ad42d67238bf.jpg` still `power_w=465.75`.

## Files Changed
1. `backend/app/main.py`
2. `backend/tests/test_device_routing.py`
3. `docs/features/algorithm-correction-p1.md`
