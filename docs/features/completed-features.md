# 已完成功能清单（截至 2026-05-11）

## 1. 后端主链路（MVP）
- 已打通 `上传图片 -> OCR -> 字段提取/路由 -> 电费估算 -> 结果返回`。
- 已提供接口：
1. `GET /api/v1/health`
2. `POST /api/v1/prototype/estimate`
3. `POST /api/v1/billing/simple`
- 已支持 `result/{request_id}` 查询并保留可观测信息。

## 2. OCR 与预处理能力
- 保持单引擎：`PaddleOCR-slim`（未引入 EasyOCR/PyTorch 双模型常驻）。
- 已集成 OpenCV 预处理：
1. 蓝框定位裁剪
2. 透视矫正（含异常熔断）
3. 小标签场景增强流程
- 已支持 OCR 文本行结构化输出（含置信度与坐标信息）。

## 3. 空调识别与算法（已稳定）
- 空调算法路径已实现并可路由：
1. `algorithm1`：`cooling_season_kwh / 1136`
2. `algorithm2`：动态曲线（`Pmax` 与 `Prated*0.35`）
- 字段兜底已实现：当缺 `Pmax` 时可回退到输入功率路径。
- 空调字段提取已支持：
1. `cooling_season_kwh`
2. `heating_season_kwh`
3. `input_power_w / rated_input_power_w / max_input_power_w`
4. `eer_or_apf`
- 空调模块本体已冻结，当前版本不再调整空调核心算法逻辑。

## 4. 多设备语义路由（P1-008 已完成）
- 已完成 `device_modules` 模块化拆分：
1. `air_conditioner.py`
2. `refrigerator.py`
3. `washing_machine.py`
4. `water_heater.py`
5. `generic_power.py`
- 已实现统一模块接口：
1. `build_candidates(lines, context)`
2. `route_algorithm(best, usage)`
- 已实现设备检测与错配处理：
1. 返回 `detected_device_type`
2. 冲突时返回 `device_mismatch_warning`
3. 可按检测结果自动切换有效算法模块

## 5. 非空调设备估算能力
- 冰箱：`daily_kwh_24h * days`
- 洗衣机：`kwh_per_cycle * cycles`（缺少 `cycles` 返回 `needs_user_input`）
- 电热水器：按额定功率进行负载区间估算（0.85~1.0）
- 通用功率设备（吹风机/厨房电热/自定义）：
1. 支持 `W` / `kW` / `V*A`
2. 按 `power * hours * days * load_factor` 估算

## 6. 接口契约扩展（已落地）
- `estimate` 新增可选请求参数：
1. `cycles`
2. `usage_mode`
- `EstimateResponse` 已新增关键字段：
1. `device_type`
2. `detected_device_type`
3. `algorithm_path`
4. `energy`
5. `needs_user_input`
6. `device_mismatch_warning`

## 7. 测试与回归
- 已新增 mock OCR 自动化测试：
`backend/tests/test_device_routing.py`
- 覆盖场景：
1. 空调 algorithm1
2. 冰箱日耗电
3. 洗衣机（含缺 cycles 提示）
4. 电热水器
5. 通用功率识别
6. 设备错配告警
- 当前该测试集已通过：`7 passed`。

## 8. 当前结论
- 基本功能已实现并可运行。
- 空调识别链路未被多设备改造破坏，回归结果可接受。
- 后续重点应转向样本质量与规则精修，而不是增加重型模型。
