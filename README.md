# 租房场景 AI 电费诊断助手

## 项目简介
这是一个面向租房用户的 AI 电费诊断项目，目标是把“拍照识别电器铭牌 -> 计算账单 -> 给出解释和建议”做成可落地的全链路产品。

系统分工明确：
1. OCR + 规则引擎负责确定性计算电费。
2. LLM Agent 负责解释和建议，不参与重算账单。
3. Lightweight RAG 提供可追溯的知识证据片段。

## 功能亮点
1. FastAPI OCR 后端（PaddleOCR + OpenCV）。
2. 多设备计费规则引擎（空调/冰箱/洗衣机/热水器/通用功率设备）。
3. Device Ledger（最多 5 台设备）与风险分层。
4. Next.js Dashboard（前端主界面）。
5. Agent 四卡片（侦探结论/电费刺客/租房建议/风险提醒）。
6. RAG Evidence Panel（展示检索证据片段）。
7. Docker Deep Health Check（OCR 运行时深度探活）。

## 技术栈
- 前端：Next.js、React、TypeScript（保留 HTML 原型页）
- 后端：Python、FastAPI
- OCR：PaddleOCR、OpenCV
- Agent：LLM Provider 抽象（mock / xiaomi / deepseek）
- RAG：Markdown 知识库 + 关键词检索（轻量版）
- 测试：pytest
- 部署：Docker、Docker Compose

## 本地启动
### 后端
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8790 --workers 1
```

访问：
- 上传页：`http://127.0.0.1:8790/prototype/upload.html`
- 健康检查：`http://127.0.0.1:8790/api/v1/health`
- 深度健康检查：`http://127.0.0.1:8790/api/v1/health?deep=true`

### 前端（Next.js Dashboard）
```powershell
cd frontend-next
npm install
npm run dev
```

访问：
- Dashboard：`http://127.0.0.1:3000`

## Docker 启动
```powershell
docker compose -p electricity-bill up --build
```

停止：
```powershell
docker compose -p electricity-bill down
```

## 当前状态
已完成：
1. FastAPI OCR 后端
2. 多设备规则引擎
3. Device Ledger
4. LLM Agent Advisor
5. Lightweight RAG Advice
6. Next.js Dashboard
7. Agent 四卡片
8. RAG Evidence Panel
9. Docker Deep Health Check
10. pytest `52 passed`

## 已知问题
1. 租房纠纷类问题的 RAG 召回稳定性仍有波动。
2. 已纳入 P1-024 后端检索调优，不阻断主流程计费与展示。

## 截图路径（占位）
可在以下路径补充演示图：
1. `docs/screenshots/upload-page.png`
2. `docs/screenshots/result-page.png`
3. `docs/screenshots/ledger-dashboard.png`
4. `docs/screenshots/agent-cards.png`
5. `docs/screenshots/rag-evidence-panel.png`

## Roadmap
1. P1-024：优化租房纠纷类 RAG 召回稳定性。
2. 云端部署与观测收口。
3. 小程序 / App 壳层接入。
4. OCR 数据集扩充与识别鲁棒性提升。
