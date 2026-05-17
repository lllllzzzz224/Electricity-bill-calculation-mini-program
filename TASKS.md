# TASKS / ROADMAP

## 2026-05-17 P1-021 Lightweight RAG Advice
- Branch: `feat/P1-021-lightweight-rag-advice`
- Status: done
- Completed:
1. Added lightweight markdown knowledge base under `backend/knowledge/`.
2. Added RAG modules:
   - `backend/app/rag/knowledge_base.py`
   - `backend/app/rag/retriever.py`
   - `backend/app/rag/rag_service.py`
3. Added API:
   - `POST /api/v1/rag/advice`
4. Added fallback behavior:
   - provider failure -> rule-based advice with `retrieved_contexts`
   - knowledge miss -> `retrieved_contexts=[]` + `当前知识库不足`
5. Added tests:
   - `backend/tests/test_rag_advice.py`

- Validation:
1. `.\backend\.venv\Scripts\python -m pytest backend\tests -q` -> `52 passed`

## 2026-05-17 P1-019 AC Algorithm2 Candidate Fix
- Branch: `feat/P1-019-ac-algorithm2-candidate-fix`
- Status: done
- Completed:
1. Added AC algorithm2 candidate safety rules in `backend/app/main.py`:
   - hard exclude `input_power_w` when it equals `cooling_capacity_w` in fixed template
   - fallback refill in `500~1500W` with score window `<= 0.12`
   - semantic conflict guard for cooling-capacity text
   - EER/APF abnormal guard (`>6` -> prefer `2.0~5.5` decimal candidate)
2. Added observability/debug fields:
   - `input_binding_risk_flags`
   - `input_candidate_switch_reason`
   - `excluded_input_candidates`
3. Added replay-style pytest coverage in `backend/tests/test_device_routing.py`:
   - 191158 high-risk case
   - 80_42 high-risk case
   - low-risk non-regression case
   - no-fallback -> `NEEDS_USER_INPUT`
4. Added feature report:
   - `docs/features/algorithm-correction-p1.md`

- Validation:
1. `.\backend\.venv\Scripts\python -m pytest backend\tests -q` -> `46 passed`
2. Replay sweep report:
   - `backend/_cache/screen_reports/ac_algorithm2_screen_all_p1019.json`
3. High-risk outcomes:
   - `191158`: no longer uses `2600` as input power (`1121.25 -> 323.44`)
   - `80_42`: no longer uses `2600` as input power (`573.06 -> NEEDS_USER_INPUT`)

## 2026-05-15 P1-015 Agent QA Hardening (Update)
- Branch: `feat/P1-015-llm-agent-advisor`
- Status: done
- Completed:
1. Hardened prompt constraints: no bill recalculation, low-confidence review reminder, no fabricated prices.
2. Hardened provider failure handling:
   - config error / call error / invalid JSON / empty output -> fallback to `rule_insights`
3. Added agent call observability logging fields:
   - `request_id`, `provider`, `model`, `elapsed_ms`, `fallback_used`, `error_code`
4. Added guardrails:
   - low-confidence warning enrichment
   - high-cost `cost_killer` insight enrichment
5. Expanded pytest coverage for provider fallback and output safety constraints.

## 2026-05-15 P1-015 LLM Agent Advisor (Update)
- Branch: `feat/P1-015-llm-agent-advisor`
- Status: done
- Completed:
1. Added provider-switchable agent architecture under `backend/app/agent/`.
2. Added provider priority and defaults:
   - default `LLM_PROVIDER=mock`
   - switchable `xiaomi` (primary) / `deepseek` (backup)
3. Added API: `POST /api/v1/agent/insights`.
4. Enforced structured JSON output schema:
   - `headline`, `summary`, `insights[]`, `actions[]`, `warnings[]`, `confidence_notes[]`
5. Added fallback policy:
   - provider config/call/output failure -> fallback to `rule_insights`
6. Added tests for provider default/config/fallback/temperature/schema/no-recalculation.

## 2026-05-15 P1-013 Device Ledger (Update)
- Branch: `feat/P1-013-device-ledger`
- Status: done
- Completed:
1. Added in-memory device ledger service with hard limit `MAX_LEDGER_ITEMS=5`.
2. Added APIs:
   - `GET /api/v1/ledger/devices`
   - `POST /api/v1/ledger/devices`
   - `PATCH /api/v1/ledger/devices/{device_id}`
   - `DELETE /api/v1/ledger/devices/{device_id}`
   - `DELETE /api/v1/ledger/devices`
3. Added risk-level tagging (`low|medium|high|unknown`) and dashboard summary fields.
4. Added pytest coverage for ledger add/delete/clear/limit/summary/risk/source-not-found.
5. Added feature doc:
   - `docs/features/device-ledger.md`

## 2026-05-15 P1-011A Docker OCR Runtime Fix (Update)
- Branch: `feat/P1-011-local-product-runtime`
- Status: done
- Completed:
1. Added OCR runtime diagnostics script:
   - `python -m app.ocr_runtime_diag --pretty`
2. Added deep health checks:
   - `GET /api/v1/health?deep=true`
   - `GET /api/v1/health/deep`
   - Deep probe runs OCR warm-up in a subprocess to isolate native crash risk.
3. Added runtime safety switches (compose defaults):
   - `OCR_IR_OPTIM=0`
   - `OCR_ENABLE_MKLDNN=0`
   - `OCR_CPU_THREADS=1`
4. Added Paddle runtime matrix controls:
   - `PADDLE_VERSION`
   - `PADDLE_INSTALL_SOURCE`
5. Set Docker default Paddle wheel path to `paddlepaddle==3.1.1` (validated stable in current Docker/WSL runtime).
6. Updated runbook/report docs:
   - `backend/LOCAL_RUNBOOK.md`
   - `docs/features/local-docker-validation.md`

- Validation snapshot:
1. `.\backend\.venv\Scripts\python -m pytest backend\tests -q` -> `35 passed`
2. `docker compose -p electricity-bill config` -> pass
3. `docker compose -p electricity-bill up --build -d` -> pass
4. `GET /api/v1/health` -> pass
5. `GET /api/v1/health?deep=true` -> pass
6. Real sample uploads (AC/Fridge/WaterHeater) all returned JSON (no empty reply)
7. `docker inspect electricity-ocr-api --format "{{.RestartCount}}"` -> `0`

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
| P1-006 | `feat/P1-006-api-contract-hardening` | 接口契约固化+关键测试 | done | 错误码、字段、最小自动化测试 |
| P1-008 | `feat/P1-008-device-ocr-profiles` | 多设备OCR语义路由与独立算法模块 | done | 按设备模块路由并通过mock OCR pytest |
| P1-009 | `feat/P1-009-frontend-device-flow` | 前端原型对齐多设备接口与拍照确认流程 | done | upload/result/processing 闭环手测通过 |
| P1-016 | `feat/P1-016-ledger-dashboard-frontend` | 结果页保存到账本 + 账本仪表盘 + Agent四卡片前端集成 | done | upload→result→ledger→agent 四卡片闭环验收通过 |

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
3. 完成 `P1-006`，接口契约与最小自动化测试已固化。
4. 完成 `P1-008`：已拆分 device modules、接入多设备算法与错配告警。
5. 完成 `P1-009`：前端三页已对齐 `usage_mode/cycles/needs_user_input/algorithm_path`，相机改为“先确认照片，再识别提交”。
6. 完成 `P1-016`：结果页已可保存到账本、跳转账本仪表盘，账本页支持设备管理与 Agent 四卡片。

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

## 2026-05-11 P1-006 Closeout
- Branch: `feat/P1-008-device-ocr-profiles`
- Status: done
- Acceptance command:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- Result: `7 passed`
- Contract confirmed:
1. `EstimateResponse` includes stable fields + `error_code`
2. input validation hardened for `device_type/usage_mode/cycles/hours_per_day/days/rate/image_size`
3. observability now includes `request_id/selected_device_type/effective_device_type/detected_device_type/elapsed_ms/used_branch/candidate_count/algorithm_path/fallback_reason`

## 2026-05-11 P1-009 Closeout
- Branch: `feat/P1-009-frontend-device-flow`
- Status: done
- Scope confirmed:
1. `upload.html` 根据设备类型动态切换输入项，按规则提交 `usage_mode`，且非洗衣机不提交 `cycles`
2. `result.html` 展示 `device_type/detected_device_type/device_mismatch_warning/algorithm_path/energy/bill/ocr_text`
3. `needs_user_input.field=cycles` 优先弹 `cycles` 输入；仅在 `fallback_required=true` 且无 `needs_user_input` 时弹手动功率
4. 相机链路支持拍照预览、确认使用照片、重新拍照，并将“确认照片”和“开始识别并计算”拆分为两个动作

## 2026-05-15 P1-016 Closeout
- Branch: `feat/P1-016-ledger-dashboard-frontend`
- Status: done
- Acceptance command:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- Result: `42 passed`
- Scope confirmed:
1. `result.html` 新增“保存到账本/查看账本”，可用当前 `request_id` 调 `POST /api/v1/ledger/devices`
2. 账本支持 5 个上限，第 6 次保存返回 `LEDGER_LIMIT_EXCEEDED`
3. 新增 `ledger.html`：展示 summary、设备卡片（含删除）、清空账本、空状态
4. `ledger.html` 调 `POST /api/v1/agent/insights` 渲染 4 张洞察卡片
5. Docker deep health 验收通过：`docker compose up --build -d` + `GET /api/v1/health?deep=true`
