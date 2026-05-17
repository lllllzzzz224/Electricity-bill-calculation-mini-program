# 决策记录（DECISIONS）

## 2026-05-10 | D-000 | 资源约束优先
- 决策：本项目所有设计以轻量服务器可承载为第一前提（2核2GB）。
- 原因：部署环境明确受限，超配架构会直接导致不可用或成本失控。
- 约束：
1. 禁止双OCR引擎常驻。
2. 禁止重复推理型双通道主流程。
3. 禁止为MVP过早引入重型分布式拆分。
- 影响：优先单体、单引擎、可解释规则与手动兜底。

## 2026-05-10 | D-001 | 先规则后训练
- 决策：先做规则版可用基线，再进入训练版（P2）。
- 原因：当前目标是 MVP 可用和闭环稳定，训练成本高且周期长。
- 影响：P1 聚焦识别稳定性、算法路径与接口契约；P2 再做模型精度升级。

## 2026-05-10 | D-002 | OCR采用单引擎单通道
- 决策：采用 `PaddleOCR-slim`，不启用双引擎常驻，不做双通道重复推理。
- 原因：目标部署环境 2核2GB，双引擎和双通道会带来 OOM/高延迟风险。
- 影响：通过规则解析和手动兜底保障可用性。

## 2026-05-10 | D-003 | Windows中文路径兼容方案
- 决策：模型镜像到可控缓存目录并显式传入模型目录，OCR直接走内存图像。
- 原因：Windows 中文用户路径下，Paddle 读模型/临时文件存在失败风险。
- 影响：OCR稳定性明显提升，避免 `inference.pdmodel` 读取异常。

## 2026-05-10 | D-004 | 空调算法双路径（仅空调）
- 决策：空调设备启用专用算法，不套用其它电器。
- 路径：
1. 优先算法一：`制冷季节耗电量 / 1136`
2. 降级算法二：动态曲线（`Pmax` + `Prated*0.35`）
3. 字段不足时兜底：`Pmax=Prated=输入功率`
- 原因：空调存在明显启停与保温阶段，定频/变频不能用统一固定功率估算。

## 2026-05-10 | D-005 | 自动识别机型并自动切换算法
- 决策：后端自动判定定频/变频，自动选算法路径，用户无需手动判断机型。
- 原因：减少用户理解负担，提高体验自然性。
- 影响：结果更贴近日常使用场景；规则必须保持可解释和可审计。

## 2026-05-10 | D-006 | 空调季节耗电量双字段入库
- 决策：后端同时解析并保存 `制冷季节耗电量`、`制热季节耗电量`。
- 原因：后续可能按季节/模式计算，需要完整字段沉淀。
- 影响：`result/{request_id}` 中保留双字段及置信度，便于复查与训练标注。

## 2026-05-11 | D-007 | P1-008 多设备OCR语义路由与独立算法模块
- 决策：保留单引擎 `PaddleOCR-slim` 与现有 OpenCV 预处理，只重构 OCR 后处理为按设备模块路由。
- 模块：新增 `backend/app/device_modules/`，按设备拆分 `air_conditioner`、`refrigerator`、`washing_machine`、`water_heater`、`generic_power`。
- 接口：`/api/v1/prototype/estimate` 新增 `cycles`、`usage_mode`，响应新增 `device_type`、`detected_device_type`、`algorithm_path`、`energy`、`needs_user_input`、`device_mismatch_warning`。
- 规则：
1. 空调继续沿用既有算法与字段提取，不做本次算法改动。
2. 冰箱按 `daily_kwh_24h * days`。
3. 洗衣机按 `kwh_per_cycle * cycles`，缺 `cycles` 返回 `needs_user_input`。
4. 热水器按额定功率走区间负载估算（0.85~1.0）。
5. 通用功率设备支持 `W` / `kW` / `V*A`。
- 影响：非空调设备不再强行走空调语义；设备错配时返回 warning 并按检测类型路由，减少误算。

## 2026-05-11 | D-008 | P1-008 收尾验收冻结
- 决策：P1-008 进入收尾冻结，空调算法本体不调整，仅保留多设备路由与接口编排。
- 验收命令：`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- 验收结果：`7 passed`
- 结论：
1. `main.py` 已按 `device_type` 进行模块路由，不再固定空调路径。
2. 错配样本返回 `device_mismatch_warning`。
3. 洗衣机缺 `cycles` 返回 `needs_user_input`。

## 2026-05-11 | D-009 | P1-006 API契约硬化
- 决策：固定 OCR API 的响应结构、错误码与输入校验策略，减少前后端联调猜测。
- 范围：
1. `POST /api/v1/prototype/estimate`
2. `POST /api/v1/billing/simple`
3. `GET /api/v1/prototype/result/{request_id}`
4. `GET /api/v1/health`
- 响应契约：
1. `EstimateResponse` 保留既有字段并新增稳定 `error_code`
2. `needs_user_input`、`device_mismatch_warning`、`observability` 全链路可回传
- 校验与错误码：
1. `INVALID_IMAGE` / `IMAGE_TOO_LARGE`
2. `INVALID_DEVICE_TYPE`
3. `INVALID_USAGE_INPUT`
4. `OCR_RUNTIME_ERROR`
5. `POWER_NOT_FOUND`
6. `NEEDS_USER_INPUT`
7. `DEVICE_MISMATCH`（非致命错配告警）
- 可观测字段最小集：
`request_id`, `selected_device_type`, `effective_device_type`, `detected_device_type`, `elapsed_ms`, `used_branch`, `candidate_count`, `algorithm_path`, `fallback_reason`
- 验收：
`.\backend\.venv\Scripts\python -m pytest backend\tests -q` -> `7 passed`

## 2026-05-11 | D-010 | P1-009 前端按后端契约编排，不在前端实现业务算法
- 决策：前端原型仅负责设备选择、参数输入、图片上传、结果展示和 `needs_user_input/fallback_required` 交互，不在前端复制计费或OCR算法。
- 原因：后续要复用到小程序/网站/App 三端，算法若分散在前端会导致口径不一致且难以审计。
- 影响：
1. 统一依赖后端字段：`device_type`、`detected_device_type`、`algorithm_path`、`energy`、`bill`、`needs_user_input`、`device_mismatch_warning`
2. `usage_mode` 固定规则：冰箱 `always_on`、洗衣机 `cycles`、其他 `hours`
3. 非洗衣机不提交 `cycles`，避免 `cycles=""` 触发 422

## 2026-05-11 | D-011 | 相机链路采用“先确认照片，再识别提交”
- 决策：拍照后先进入本地预览确认态，不立即请求 `/api/v1/prototype/estimate`；只有点击“开始识别并计算”才发起后端识别。
- 原因：用户需先确认铭牌是否完整清晰，再填写设备参数，减少误拍导致的 OCR 失败与重试成本。
- 影响：
1. 前端状态拆分为 `idle -> preview -> ready -> submitting`
2. 支持“重新拍照”覆盖旧 `capturedBlob`，并与相册上传走同一最终提交按钮
3. camera 上传补充元数据：`image_source=camera`、`capture_width`、`capture_height`、`capture_mime`、`capture_size_bytes`

## 2026-05-15 | D-012 | P1-011A Docker OCR Runtime Fix
- 决策：保持单引擎 `PaddleOCR-slim` 与现有业务算法不变，仅通过运行时与可观测性改造修复 Docker 内 OCR 崩溃风险。
- 原因：
1. 容器内真实图片上传曾触发 `SIGILL/Illegal instruction`，导致客户端 `Empty reply from server`。
2. 目标机器是 `2核2GB`，不能通过引入第二套 OCR 引擎或双路常驻推理解决。
- 落地：
1. 增加深度健康检查：
   - `GET /api/v1/health?deep=true`
   - `GET /api/v1/health/deep`
   深度检查在子进程执行 OCR 预热，避免 native crash 直接打死主进程。
2. 增加 OCR 运行时诊断脚本 `backend/app/ocr_runtime_diag.py`，输出 Python/Paddle/PaddleOCR/OpenCV/CPU flags/基础镜像信息。
3. 默认启用保守运行时参数（Docker 环境）：
   - `OCR_IR_OPTIM=0`
   - `OCR_ENABLE_MKLDNN=0`
   - `OCR_CPU_THREADS=1`
4. 增加 Paddle 版本矩阵能力：
   - `PADDLE_VERSION`
   - `PADDLE_INSTALL_SOURCE`
   并将 Docker 默认 wheel 设为已通过本地容器稳定性验收的 `paddlepaddle==3.1.1`。
5. 保持 slim 镜像并补齐 OpenCV 运行依赖：
   - `libgl1`
   - `libglib2.0-0`
   - `libgomp1`
- 验收状态：
1. `.\backend\.venv\Scripts\python -m pytest backend\tests -q` -> `35 passed`。
2. `docker compose -p electricity-bill config` -> pass。
3. `docker compose -p electricity-bill up --build -d` -> pass。
4. `GET /api/v1/health` 与 `GET /api/v1/health?deep=true` -> pass。
5. 空调/冰箱/热水器样本上传请求均返回 JSON，未再出现 `Empty reply`。
6. `docker inspect electricity-ocr-api --format "{{.RestartCount}}"` -> `0`，无重启循环。
## 2026-05-15 | D-013 | P1-013 Device Ledger uses in-memory store only
- 决策：`P1-013` 账本阶段只实现进程内内存账本，不接数据库、不接登录、不接LLM。
- 原因：
1. 当前目标是先打通本地 MVP 闭环，前端首页最多展示 5 个设备仪表盘。
2. 目标部署规格为 `2核2GB`，引入数据库会增加资源占用与运维复杂度。
3. 现有 `request_id -> estimate result` 内存结果池已可复用，满足短链路账本需求。
- 约束：
1. 账本最多保存 `5` 个设备，超出直接返回 `LEDGER_LIMIT_EXCEEDED`。
2. 账本风险等级仅作仪表盘提示，不参与改写原始 OCR/算法结果。
3. 保持现有 OCR 引擎与设备算法不变。
## 2026-05-15 | D-014 | P1-015 LLM provider priority and fail-safe strategy
- 决策：`LLM_PROVIDER` 默认值设为 `mock`，provider 优先级定义为 `mock -> xiaomi -> deepseek`（业务切换时可配置）。
- 原因：
1. 本地开发与回归测试应零 API 成本，默认使用 mock。
2. 正式环境以已有 Xiaomi mini API 为主，DeepSeek 作为备用切换路径。
3. 保持 provider 抽象层，避免把单一厂商调用写死到业务服务。
- 约束：
1. LLM 不参与电费计算，只基于 `ledger_summary/devices/rule_insights/tenant_context` 做诊断文案。
2. API key 仅允许后端环境变量读取，不暴露前端。
3. `temperature` 语义为随机性，默认 `0.3`，建议范围 `0.2~0.4`。
4. LLM 调用失败或配置异常时，必须 fallback 到 `rule_insights`，不影响主链路可用性。
## 2026-05-15 | D-015 | Agent explains only, never calculates
- Decision: `P1-015` Agent is limited to interpretation and advice. It must never recalculate monthly electricity values.
- Why:
1. Billing computation already has deterministic backend rules and device algorithms.
2. LLM variability is unsuitable for numerical source-of-truth.
3. Dashboard requires stable, explainable output for tenant-facing cards.
- Rules:
1. Agent input scope is fixed to `ledger_summary`, `devices`, `rule_insights`, `tenant_context`.
2. Prompt explicitly forbids formula derivation and overriding `monthly_yuan` / `monthly_kwh`.
3. Provider failure must fallback to `rule_insights` and keep endpoint available.

## 2026-05-15 | D-016 | P1-016 前端闭环优先于算法迭代
- 决策：本阶段先完成产品可用闭环 `upload -> result -> ledger -> agent cards`，不改 OCR 算法、不改计费算法、不改接口结构。
- 原因：
1. 当前核心风险是“识别结果无法沉淀到账本、用户找不到账本入口”，而不是算法本体。
2. 账本与洞察入口打通后，用户才能形成持续使用路径并支撑后续算法迭代验证。
- 落地：
1. `result.html` 增加“保存到账本”“查看账本”按钮与保存态反馈。
2. 新增 `ledger.html`，接入 `GET/POST/PATCH/DELETE /api/v1/ledger/devices` 的前端消费能力（本阶段使用 GET/POST/DELETE）。
3. 账本页接入 `POST /api/v1/agent/insights`，固定展示四张卡片（侦探结论/电费刺客/租房建议/风险提醒）。
4. 账本上限 `5` 以前端提示+后端判定双保险执行，权威结果以后端 `LEDGER_LIMIT_EXCEEDED` 为准。
- 验收结果：
1. `pytest`：`42 passed`
2. 账本上限：第 6 次保存返回 `409 + LEDGER_LIMIT_EXCEEDED`
3. 删除与清空可恢复可添加状态
4. Docker deep health：`/api/v1/health?deep=true` 返回 `deep_health.pass=true`
## 2026-05-17 | D-017 | P1-019 AC Algorithm2 candidate safety guard
- Decision: keep OCR engine and device routing unchanged; apply minimal candidate safety filtering before AC algorithm routing.
- Why:
1. Two high-risk samples were overestimated because `cooling_capacity_w` was mis-bound as `input_power_w`.
2. The failure mode is candidate selection conflict, not OCR runtime availability.
3. Target server remains `2C2G`, so low-cost rule correction is preferred.
- Applied rules:
1. In `fixed_gb12021_3`, exclude `input_power_w` when it equals `cooling_capacity_w` and comes from `label_rule`.
2. Refill from fallback `input_power_w` candidates in `500~1500W` with score delta `<=0.12`.
3. Treat `制冷量/冷量/额定制冷量/cooling` source text as conflicting for input-power.
4. If no safe fallback exists, return `NEEDS_USER_INPUT` instead of forcing cooling-capacity-as-input.
5. For fixed template, if `eer_or_apf > 6` and `2.0~5.5` decimal candidate exists, prefer decimal.
- Observability additions:
1. `input_binding_risk_flags`
2. `input_candidate_switch_reason`
3. `excluded_input_candidates`
- Validation:
1. `.\backend\.venv\Scripts\python -m pytest backend\tests -q` passed.
2. Replay sweep confirms:
   - `191158`: `1121.25 -> 323.44`, no longer uses `2600` as input power.
   - `80_42`: no longer uses `2600`; returns `NEEDS_USER_INPUT` when no safe fallback.

## 2026-05-17 | D-018 | P1-021 Lightweight RAG without vector database
- Decision: v1 RAG uses markdown knowledge files + keyword retrieval + existing LLM provider abstraction.
- Why:
1. Current knowledge scope is small and can be fully loaded in memory.
2. `2C2G` target server favors low runtime overhead and minimal dependencies.
3. Avoid introducing new infra (Milvus/Pinecone/FAISS) before retrieval quality baseline is validated.
4. Keep API contract stable so vector retrieval can be swapped in later without frontend changes.
- Rules:
1. No LangChain, no vector DB in v1.
2. LLM must not recalculate electricity bill.
3. Provider errors must fallback to rule-based advice and still return `retrieved_contexts`.
4. If retrieval context is insufficient, response must state `当前知识库不足`.
