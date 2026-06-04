# P1-016 Ledger Dashboard Frontend

## Scope
- Branch: `feat/P1-016-ledger-dashboard-frontend`
- Goal: 完成前端产品闭环，不新增算法能力。
- Closed loop:
`upload.html -> result.html -> 保存到账本 -> ledger.html -> Agent 四卡片`

## What was integrated

### 1) Result page integration (`/prototype/result.html`)
- Added buttons:
1. 保存到账本
2. 查看账本
- Save action:
`POST /api/v1/ledger/devices` with current `request_id`:
```json
{
  "estimate_result": {
    "request_id": "<current_request_id>"
  }
}
```
- Feedback:
1. 成功：`已保存到账本。当前账本设备：x/5`
2. 失败且已满：`LEDGER_LIMIT_EXCEEDED（账本最多 5 个设备）`

### 2) Ledger dashboard page (`/prototype/ledger.html`)
- Data source:
`GET /api/v1/ledger/devices`
- Summary fields rendered:
1. `total_monthly_yuan`
2. `total_monthly_kwh`
3. `device_count/max_devices`
4. `highest_cost_device_id` (映射到设备名)
5. `risk_level` (前端聚合展示)
- Device cards (max 5):
1. `name`
2. `device_type`
3. `monthly_yuan`
4. `monthly_kwh`
5. `risk_level`
6. `algorithm_path`
7. `confidence`
8. delete action (`DELETE /api/v1/ledger/devices/{device_id}`)
- Clear ledger:
`DELETE /api/v1/ledger/devices` (with confirm dialog)
- Empty state:
1. 空账本提示
2. 返回上传页入口

### 3) Agent insights cards on ledger page
- API:
`POST /api/v1/agent/insights`
- Frontend only consumes backend output, no direct LLM call.
- Four cards:
1. 侦探结论
2. 电费刺客
3. 租房建议
4. 风险提醒

## Validation snapshot (P1-016 closeout)

### Pytest
- Command:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- Result:
`42 passed`

### Local flow checks
- Estimate + result retrieval: pass
- Save to ledger: pass
- Ledger summary/device list rendering: pass
- Limit to 5 devices: pass (`409 + LEDGER_LIMIT_EXCEEDED` on 6th)
- Delete one device and continue: pass
- Clear ledger and empty state: pass
- Agent insights response keys present: pass

### Docker deep health
- `docker compose -p electricity-bill up --build -d`: pass
- `GET /api/v1/health?deep=true`: pass (`deep_health.pass=true`)

## Out of scope (not changed)
1. OCR 算法与识别策略
2. 电费计算算法
3. 后端接口结构
4. LLM provider 机制
5. UI 美化设计
