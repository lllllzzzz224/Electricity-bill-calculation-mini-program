# P1-021 Lightweight RAG Advice

## Scope
- Branch: `feat/P1-021-lightweight-rag-advice`
- Goal: add lightweight RAG advice endpoint without changing OCR, ledger, or existing agent pipelines.
- Constraints:
1. No Milvus / Pinecone / FAISS.
2. No LangChain.
3. Keep API key backend-only.
4. LLM must not recalculate electricity bills.
5. Keep runtime lightweight for `2C2G`.

## Added Files
- `backend/knowledge/tenant-electricity-disputes.md`
- `backend/knowledge/inverter-ac-saving-tips.md`
- `backend/knowledge/water-heater-saving-tips.md`
- `backend/app/rag/knowledge_base.py`
- `backend/app/rag/retriever.py`
- `backend/app/rag/rag_service.py`
- `backend/app/rag/__init__.py`
- `backend/tests/test_rag_advice.py`

## Retrieval Design (No Vector DB)
1. Load markdown files from `backend/knowledge/`.
2. Split by heading and paragraph into small chunks.
3. Score each chunk with keyword matching:
   - device hints
   - risk hints
   - question tokens
   - tenant dispute tokens
4. Add lightweight boosts:
   - AC high monthly bill -> prefer `inverter-ac-saving-tips.md`
   - dispute question -> prefer `tenant-electricity-disputes.md`
5. Return top `2~3` chunks as `retrieved_contexts`.

## API
- Endpoint: `POST /api/v1/rag/advice`
- Request:
1. `device_type`
2. `monthly_yuan`
3. `monthly_kwh`
4. `risk_level`
5. `question` (optional)
6. `city` (optional)
7. `tenant_context` (optional)

- Response:
1. `success`
2. `retrieved_contexts[]`
3. `headline`
4. `summary`
5. `actions[]`
6. `warnings[]`
7. `provider`
8. `fallback_used`

## Prompt Guardrails
1. Must answer based on `retrieved_contexts`.
2. Must not fabricate policy/regulation details.
3. Must not fabricate product pricing.
4. Must not recalculate electricity bill.
5. Must provide actionable tenant-facing advice.
6. If context is insufficient, explicitly return `当前知识库不足`.

## Fallback Behavior
If provider fails or output violates constraints:
1. Return `retrieved_contexts` anyway.
2. Return rule-based advice.
3. Keep endpoint success response (`fallback_used=true`), avoid hard failure.

## Why v1 avoids Vector DB
1. Current KB is small (3 markdown docs) and can be fully loaded in memory.
2. Keyword retrieval has near-zero ops overhead and no external dependency.
3. Fits `2C2G` deployment target and reduces operational complexity.
4. Allows future migration to embeddings/vector store without API contract change.

## Validation
- Command:
`.\backend\.venv\Scripts\python -m pytest backend\tests -q`
- Result: `52 passed`
