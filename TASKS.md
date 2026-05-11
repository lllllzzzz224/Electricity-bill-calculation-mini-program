# TASKS / ROADMAP

## 状态说明
- `todo`：未开始
- `doing`：开发中
- `done`：已完成
- `blocked`：阻塞中

## 当前迭代（P1）
| ID | 分支 | 任务 | 状态 | 验收方式 |
|---|---|---|---|---|
| P1-001 | `feat/P1-001-tariff-data-model` | 城市电价基础模型 | done | 配置与计算单测通过 |
| P1-002 | `feat/P1-002-prototype-chain` | MVP三页闭环（上传/处理中/结果） | done | 页面可走通完整链路 |
| P1-003 | `feat/P1-003-ocr-pipeline` | OCR预处理 + 功率提取 + 手动兜底 | done | 失败可兜底，结果可返回 |
| P1-004 | `feat/P1-004-win-path-stability` | Windows中文路径兼容 | done | 不再报模型文件读取异常 |
| P1-005 | `feat/P1-005-ocr-qa-benchmark` | 20张样本基线测试报告 | doing | 输出命中率/耗时/fallback率 |
| P1-006 | `feat/P1-006-api-contract-hardening` | 接口契约固化+关键测试 | todo | 错误码、字段、最小自动化测试 |
| P1-008 | `feat/P1-008-device-ocr-profiles` | 多设备OCR语义路由与独立算法模块 | done | 按设备模块路由并通过mock OCR pytest |

## 空调算法专项（并入P1）
| ID | 分支 | 任务 | 状态 | 验收方式 |
|---|---|---|---|---|
| AC-001 | `feat/P1-005-ocr-qa-benchmark` | 变频算法一：`制冷季节耗电量/1136` | done | 示例图结果与手算一致 |
| AC-002 | `feat/P1-005-ocr-qa-benchmark` | 动态算法二（Pmax/Prated） | done | 有字段时命中动态估算 |
| AC-003 | `feat/P1-005-ocr-qa-benchmark` | 定频/变频自动分流 | done | 不需用户手动判断机型 |
| AC-004 | `feat/P1-005-ocr-qa-benchmark` | 同时写入冷季/热季耗电量字段 | doing | `result/{request_id}` 可见双字段 |

## 下一阶段（P2）
| ID | 分支 | 任务 | 状态 | 验收方式 |
|---|---|---|---|---|
| P2-001 | `feat/P2-001-ocr-dataset-labeling` | OCR标注体系与样本集 | todo | 20-50张样本标注完成 |
| P2-002 | `feat/P2-002-ocr-structured-extract` | 字段级结构化识别训练 | todo | 字段命中率显著高于规则版 |
| P2-003 | `feat/P2-003-benchmark-report-v2` | 训练版对照基线报告 | todo | 与P1报告横向对比 |

## 本周立即动作
1. 完成 `AC-004`，确认后端返回冷/热季耗电量双字段。
2. 跑 `P1-005` 20张样本并产出基线报告。
3. 启动 `P1-006`，补接口契约与最小自动化测试。
4. 完成 `P1-008`：已拆分 device modules、接入多设备算法与错配告警。

## 2026-05-11 P1-008 Closeout
- Branch: `feat/P1-008-device-ocr-profiles`
- Status: done
- Acceptance command:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- Result: `7 passed`
- Scope confirmed:
1. `air_conditioner` / `refrigerator` / `washing_machine` / `water_heater` / `generic_power`
2. `main.py` routes by `device_type` module, not fixed AC path
3. mismatch warning and washer `needs_user_input(cycles)` enabled
