# Feature: OCR QA Benchmark（P1-005）

## 目标
- 建立规则版的可量化基线，作为 P2 训练版对照标准。

## 本次跑测口径（2026-05-10）
- 请求数：20
- 样本目录：`test photos/qa_collected`
- 样本构成：
- `sample_01`~`sample_10`：浏览器采集的空调/热水器商品图（含标签区域）
- `sample_11`~`sample_20`：基于前10张的轻度增强样本（旋转/亮度/对比度/轻模糊）
- 接口：`POST /api/v1/prototype/estimate`
- 参数：`hours_per_day=8`, `days=30`, `landlord_rate_yuan_per_kwh=1.5`, `device_type=AIR_CONDITIONER_INVERTER`

## 统计指标
1. 命中率：`success=true` 占比
2. 平均耗时：单次接口端到端耗时（ms）
3. fallback触发率：`fallback_required=true` 占比
4. fallback原因分布：`message` 聚合

## 本次结果（P1 基线复跑，2026-05-10）
- 命中率：`2/20 = 10.0%`
- fallback率：`18/20 = 90.0%`
- 平均耗时：`880.04ms`
- 耗时分位：`p50=688.46ms`, `p95=1369.62ms`
- 耗时区间：`min=288.41ms`, `max=3859.33ms`
- 失败类型分布：
- `power not found in OCR text`：18

## 空调双季节字段端到端验证
- 校验方式：每次 `estimate` 后立即读取 `result/{request_id}`，检查以下字段是否稳定返回且非空：
- `cooling_kwh`
- `heating_kwh`
- `cooling_confidence`
- `heating_confidence`
- 校验结果：
- `result/{request_id}` 可读稳定率：`20/20 = 100%`
- 同时满足双季节字段+置信度非空的样本数：`0/20`
- 验收阈值：`>=3`
- 验收结论：`未通过`
- 缺失原因分布（来自 `ac_observability.season_missing_reasons`）：
- `cooling_kwh_missing`: 20
- `cooling_confidence_missing`: 20
- `heating_kwh_missing`: 20
- `heating_confidence_missing`: 20
- `algorithm1_season_hit_missing`: 20

## 验收结论
- 闭环层面：20/20 均返回结果（命中或兜底），满足 MVP 闭环要求。
- 基线指标已沉淀：命中率、fallback率、平均耗时、失败类型分布已输出，可作为 P2 对照。
- 空调双季节字段验收未通过（0/20），后续需补充“含冷/热季字段”的定向样本并优化季节字段抽取。

## 报告文件
- 结构化明细报告（20条逐条记录）：`docs/features/ocr-qa-baseline-report-p1.json`
