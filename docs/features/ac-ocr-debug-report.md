# P1-019 AC OCR Debug Report

## Scope
- Branch: `feat/P1-019-ac-ocr-debug-tracing`
- Debug API: `POST /api/v1/debug/ocr-trace` (or `estimate` with `debug=true`)
- Samples traced (3):
- `屏幕截图 2026-05-11 191158.png` (reproduced `power_w=1121.25`)
- `462b3892-7ffe-4d57-a7d1-c1d885d92c45.jpg`
- `d3029266a00fe879ae33ad42d67238bf.jpg`
- Raw trace dump: `docs/features/ac-ocr-debug-trace-samples.json`

## What Was Added
- `debug_trace` in response when debug mode is enabled (default off).
- Full trace blocks:
- `image_info`
- `preprocess_trace`
- `ocr_trace` with coordinates and normalized positions
- `ac_field_trace` with candidate groups and template region ranges
- `routing_trace` with selected path/power/formula and rejected candidates
- `billing_trace`
- Debug images saved to: `backend/_cache/debug/{request_id}/`
- `01_original.png`, `02_rectified.png`, `03_roi_crop.png` (if ROI), `04_final_ocr_input.png`
- New endpoint: `POST /api/v1/debug/ocr-trace`
- Debug cache retention limit enabled: keep latest `MAX_DEBUG_TRACE_DIRS` (default 40).

## Reproduced Case (`power_w=1121.25`)
- Sample: `屏幕截图 2026-05-11 191158.png`
- Result:
- `algorithm_path=algorithm2`
- `source=ac_fixed_dynamic`
- `power_w=1121.25`
- `monthly_kwh=269.1`
- `monthly_yuan=403.65`

### Coordinate/Binding Evidence
- Template detected: `fixed_gb12021_3`
- Number `3.47`:
- Bound to `eer_or_apf` (expected), and also had a weak `input_power_w` candidate.
- Number `750`:
- Candidate exists for `input_power_w` with score `0.7296`.
- Number `2600`:
- Candidate exists for `cooling_capacity_w` (score `0.8788`) and another `input_power_w` candidate (score `0.8444`) from noisy line text.
- Rejected candidates include `input_power_w=750` with reason `weaker_than_selected`.

### Why `1121.25` Was Selected
- Not a direct raw OCR value.
- Comes from `algorithm2` formula path:
- `E_day = (Pmax/1000)*t1 + (Prated*0.35/1000)*t2`
- then equivalent `power_w` is back-calculated from `exact_energy_kwh`.
- Because candidate ranking picked a stronger/high-value input power candidate over `750`, final equivalent power became high.

## Original vs Rectified Branch
- Trace now includes `routing_trace.branch_compare` for both branches.
- In reproduced sample:
- Selected branch: `original`
- `original`: 9 OCR lines, 13 candidates, `algorithm2`
- `rectified`: 9 OCR lines, 12 candidates, `algorithm2`
- For this case, branch difference is minor; root cause is candidate binding/ranking.
- In other samples branch difference can change candidate count, so this trace is still required.

## Direct Answers
1. Root cause category:
- Main: **coordinate/template candidate binding issue + OCR line noise fragmentation**
- Not primary: ROI over-cropping (in these 3 traces, `roi_input=None`, no frontend ROI cut evidence).
- Not primary: algorithm routing bug (routing follows available best candidates).

2. If template/binding issue, fix template region or candidate priority?
- Prioritize **candidate priority/binding rules** first (especially disambiguating `input_power_w` vs `cooling_capacity_w`).
- Template region tuning is secondary and should be based on this new trace evidence.

3. If `750` is recognized, why not used as `input_power_w`?
- It was generated as a candidate, but lost in ranking (`weaker_than_selected`) to another higher-score candidate.

4. Why was `2600` not constrained to `cooling_capacity_w` only?
- It was correctly generated as `cooling_capacity_w`, but also produced an `input_power_w` candidate due to OCR text/label noise and label-rule fallback.
- That cross-field candidate then influenced algorithm2 inputs.

## Acceptance Check
- `pytest backend/tests -q`: passed (`42 passed`)
- `debug=false`: existing estimate behavior unchanged (`debug_trace` remains `None`)
- `debug=true` or `/api/v1/debug/ocr-trace`: returns full trace blocks
- Debug cache images visible under `backend/_cache/debug/{request_id}/`
