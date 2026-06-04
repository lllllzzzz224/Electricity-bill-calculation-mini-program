# Feature: LLM Agent Advisor (P1-015)

## Provider Priority
1. `mock` (default, local test, no API cost)
2. `xiaomi` (primary production provider)
3. `deepseek` (backup provider)

Default env:
```env
LLM_PROVIDER=mock
LLM_TEMPERATURE=0.3
```

Provider switch examples:
```env
# local/default
LLM_PROVIDER=mock

# production primary
LLM_PROVIDER=xiaomi
XIAOMI_API_KEY=xxx
XIAOMI_BASE_URL=xxx
XIAOMI_MODEL=xxx

# backup
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=xxx
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-v4-flash
```

## Security
- API keys are loaded from backend environment variables only.
- Frontend never receives provider keys.

## Data Scope
LLM input is limited to:
- `ledger_summary`
- `devices`
- `rule_insights`
- `tenant_context`

LLM is not allowed to recalculate electricity bills.

Prompt hard constraints:
- never recalculate bill numbers
- never output formulas
- never overwrite `monthly_yuan` / `monthly_kwh`
- must remind manual review for low-confidence devices
- must not fabricate product prices

## Endpoint
`POST /api/v1/agent/insights`

Response schema:
- `headline`
- `summary`
- `insights[]`
- `actions[]`
- `warnings[]`
- `confidence_notes[]`

## Fallback
If provider configuration is invalid, provider call fails, or provider output is invalid:
- service falls back to rule-based insights (`rule_insights`)
- request still returns structured JSON
- main flow remains available
- covered cases include timeout, rate-limit, non-JSON, and empty content

## Observability
Each agent call logs:
- `request_id`
- `provider`
- `model`
- `elapsed_ms`
- `fallback_used`
- `error_code`

## Modules
`backend/app/agent/`
- `provider_base.py`
- `mock_provider.py`
- `xiaomi_provider.py`
- `deepseek_provider.py`
- `prompt_builder.py`
- `insight_schema.py`
- `agent_service.py`

## Validation
Run:
```powershell
.\backend\.venv\Scripts\python -m pytest backend\tests -q
```

QA coverage includes:
1. mock provider path
2. xiaomi missing key fallback
3. provider exception fallback
4. invalid JSON fallback
5. low-confidence warning enrichment
6. high-cost `cost_killer` insight enrichment
7. response schema validation
8. prompt key-safety check (no API key leak)
9. no monthly field overwrite by LLM output
10. endpoint frontend-shape compatibility
