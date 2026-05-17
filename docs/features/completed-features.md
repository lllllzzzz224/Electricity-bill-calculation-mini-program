# 已完成功能汇总（截至 2026-05-11）

## 1) MVP 主链路已跑通
- 上传图片 -> OCR -> 字段提取/语义路由 -> 电费计算 -> 结果返回。
- 可用接口：
1. `GET /api/v1/health`
2. `POST /api/v1/prototype/estimate`
3. `POST /api/v1/billing/simple`
4. `GET /api/v1/prototype/result/{request_id}`

## 2) OCR 与预处理（轻量架构）
- 保持单引擎：`PaddleOCR-slim`。
- 未引入 EasyOCR/PyTorch/双模型常驻。
- 保留 OpenCV 预处理能力：
1. 蓝框定位与裁剪
2. 透视矫正（含熔断）
3. 小标签增强分支
- 约束保持：单请求单次 OCR 推理，不做 camera 专属二次 OCR。

## 3) 多设备 OCR 语义路由（P1-008）
- 已完成模块化目录：`backend/app/device_modules/`
1. `air_conditioner.py`
2. `refrigerator.py`
3. `washing_machine.py`
4. `water_heater.py`
5. `generic_power.py`
- `main.py` 已按 `device_type` 路由模块，不再固定空调路径。
- 支持 `detected_device_type` 与 `device_mismatch_warning`，用于设备错配告警与可观测。

## 4) 各设备算法现状
- 空调（保持稳定，不做本轮算法重构）：
1. 优先算法1：`cooling_season_kwh / 1136`
2. 降级算法2：动态曲线（`Pmax` 与 `Prated*0.35`）
- 冰箱：
1. 识别 `daily_kwh_24h`
2. 计算 `total_kwh = daily_kwh_24h * days`
3. 已去掉误导性的“等效功率”展示输出（`power_w=None`）
- 洗衣机：
1. 识别 `kwh_per_cycle`
2. 计算 `total_kwh = kwh_per_cycle * cycles`
3. 缺 `cycles` 返回 `needs_user_input`
- 电热水器：按额定功率与负载区间估算（MVP）
- 通用功率设备：支持 `W` / `kW` / `V*A`

## 5) P1-006 接口契约硬化
- `EstimateResponse` 已稳定返回关键字段：
`success/request_id/device_type/detected_device_type/power_w/source/confidence/match_text/energy/bill/algorithm_path/field_candidates/observability/fallback_required/needs_user_input/device_mismatch_warning/error_code/message`
- 输入校验已落地：
1. `hours_per_day` 在 `(0,24]`
2. `days` 在 `[1,31]`
3. `landlord_rate_yuan_per_kwh` 在 `(0,10]`
4. `usage_mode` 在 `hours/cycles/always_on`
5. `device_type` 必须在支持集合内
6. 图片非空且不超过 `MAX_IMAGE_BYTES`

## 6) cycles 表单兼容修复（已完成）
- `cycles` 从 `Optional[int]` 改为字符串接收并手动规范化。
- 兼容：
1. `cycles` 缺失 -> `None`
2. `cycles=""` -> `None`
- 洗衣机在 `cycles` 缺失时不再 422，返回 `needs_user_input`。
- 仅当 `cycles` 存在但不是正整数时返回 `INVALID_USAGE_INPUT`。

## 7) P1-009B Camera Capture Contract（后端配合）
- `POST /api/v1/prototype/estimate` 新增可选表单字段：
1. `image_source`（`file|camera`，默认 `file`）
2. `capture_width`
3. `capture_height`
4. `capture_mime`
5. `capture_size_bytes`
- 行为：
1. `image` 仍必填
2. `image_source=camera` 只记录观测，不改 OCR 路由
3. `capture_size_bytes` 缺失不失败，记 warning
4. `capture_mime` 非 `image/jpeg|image/png|image/webp` 返回 `INVALID_IMAGE`
5. 图片空内容返回 `INVALID_IMAGE`
6. decode 失败返回 `IMAGE_DECODE_FAILED`
7. 小尺寸（<200）仅 warning，不强失败
8. 持续遵守 `MAX_IMAGE_BYTES`
- `observability` 已新增：
`image_source/upload_filename/upload_content_type/upload_size_bytes/capture_width/capture_height/capture_mime/capture_size_bytes/image_decode_success/image_decode_shape/upload_warnings`

## 8) 当前测试状态
- 后端 pytest：
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- 最新结果：`18 passed`

## 9) 结论
- 目前“基础可用功能”已实现并稳定可跑。
- 后续重点应放在样本质量、前端交互细化与线上部署验收，不需要破坏当前轻量单引擎架构。
