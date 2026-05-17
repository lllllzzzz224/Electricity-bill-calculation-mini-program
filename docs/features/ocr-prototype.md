# Feature: OCR Prototype 闭环

## P1-008 多设备OCR语义路由（2026-05-11）
- 目标：在不增加 OCR 引擎的前提下，把非空调设备从“空调专用语义链路”中解耦。
- 硬约束：仍为 `PaddleOCR-slim + OpenCV` 单次OCR，不引入 EasyOCR/PyTorch 双常驻。
- 目录重构：新增 `backend/app/device_modules/`，按设备拆分字段候选和算法路由：
1. `air_conditioner.py`（复用既有空调字段与算法，不改空调算法本体）
2. `refrigerator.py`
3. `washing_machine.py`
4. `water_heater.py`
5. `generic_power.py`
- 路由策略：
1. 先做 `detected_device_type` 评分。
2. 若用户选择设备与OCR强锚点冲突，返回 `device_mismatch_warning` 并切换到检测设备模块。
3. 输出统一 `algorithm_path` 与 `field_candidates`，便于QA复盘。
- 计费规则补齐：
1. 冰箱：`daily_kwh_24h * days`
2. 洗衣机：`kwh_per_cycle * cycles`；缺 `cycles` 返回 `needs_user_input`
3. 热水器：额定功率+负载区间估算（0.85~1.0）
4. 通用功率：支持 `W` / `kW` / `V*A`
- 接口变化（`POST /api/v1/prototype/estimate`）：
1. 新增入参：`cycles`、`usage_mode`
2. 新增出参：`device_type`、`detected_device_type`、`algorithm_path`、`energy`、`needs_user_input`、`device_mismatch_warning`
- 验证：新增 `backend/tests/test_device_routing.py`（mock OCR），覆盖空调、冰箱、洗衣机、热水器、通用功率、设备错配。

## 目标
- 实现从上传图片到结果展示的最小闭环。
- 保证 OCR 失败时可手动输入功率继续完成计算。

## 当前实现
- 页面：`upload.html` / `processing.html` / `result.html`
- 接口：
1. `GET /api/v1/health`
2. `POST /api/v1/prototype/estimate`
3. `POST /api/v1/billing/simple`
- 流程：上传 -> 预处理 -> OCR -> 规则解析 -> 计算 -> 结果页。

## 核心约束
- 单引擎单通道 OCR（PaddleOCR-slim）。
- 2核2GB 部署目标，优先稳定。
- 手动兜底范围：`100-5000W`。

## 验收点
1. 上传可成功触发接口。
2. OCR成功时返回结构化结果。
3. OCR失败时自动进入手动兜底并可完成计费。

## P1-008 Closeout (2026-05-11)
- OCR engine policy:
1. Keep single `PaddleOCR-slim`
2. No EasyOCR
3. No PyTorch model service
- Device modules confirmed:
1. `air_conditioner`
2. `refrigerator`
3. `washing_machine`
4. `water_heater`
5. `generic_power`
- API routing confirmed:
1. `main.py` routes by `device_type` module
2. mismatch returns `device_mismatch_warning`
3. washer missing `cycles` returns `needs_user_input`
- Acceptance:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- Result:
`7 passed`

## P1-006 API Contract Hardening (2026-05-11)
- Target:
stabilize API contract, input validation and error codes for frontend integration.
- Endpoint scope:
1. `POST /api/v1/prototype/estimate`
2. `POST /api/v1/billing/simple`
3. `GET /api/v1/prototype/result/{request_id}`
4. `GET /api/v1/health`
- Stable response:
`EstimateResponse` includes `error_code` and keeps core fields:
`success/request_id/device_type/detected_device_type/power_w/source/confidence/match_text/energy/bill/algorithm_path/field_candidates/observability/fallback_required/needs_user_input/device_mismatch_warning/message`.
- Input validation:
1. `hours_per_day` in `(0, 24]`
2. `days` in `[1, 31]`
3. `landlord_rate_yuan_per_kwh` in `(0, 10]`
4. `cycles` must be `>0` when provided
5. `usage_mode` in `hours/cycles/always_on`
6. `usage_mode=cycles` requires `cycles`
7. `device_type` must be in supported set
8. image must be non-empty and `<= MAX_IMAGE_BYTES`
- Error codes:
`INVALID_IMAGE`, `IMAGE_TOO_LARGE`, `INVALID_DEVICE_TYPE`, `INVALID_USAGE_INPUT`, `OCR_RUNTIME_ERROR`, `POWER_NOT_FOUND`, `NEEDS_USER_INPUT`, `DEVICE_MISMATCH`.
- Observability minimum fields:
`request_id`, `selected_device_type`, `effective_device_type`, `detected_device_type`, `elapsed_ms`, `used_branch`, `candidate_count`, `algorithm_path`, `fallback_reason`.
- Acceptance:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q` -> `7 passed`
