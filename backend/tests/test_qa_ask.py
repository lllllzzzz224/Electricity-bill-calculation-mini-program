from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.rag.sqlite_knowledge_base import SQLiteKnowledgeBase


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def test_sqlite_kb_initializes_and_seeds(tmp_path: Path) -> None:
    db_path = tmp_path / "electricity_knowledge.db"
    kb = SQLiteKnowledgeBase(db_path=db_path)
    kb.ensure_initialized()
    first_count = kb.chunk_count()
    kb.ensure_initialized()
    assert db_path.exists()
    assert first_count > 0
    assert kb.chunk_count() == first_count


def test_qa_ask_hits_tenant_dispute(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ELECTRICITY_KB_PATH", str(tmp_path / "qa-tenant.db"))
    res = client.post(
        "/api/v1/qa/ask",
        json={
            "question": "房东 电价 分摊 怎么核对",
            "ledger_summary": {"total_monthly_yuan": 420},
            "devices": [],
            "top_k": 5,
        },
    )
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["answer_mode"] == "knowledge_found"
    assert len(body["retrieved_contexts"]) >= 1
    categories = {item["category"] for item in body["retrieved_contexts"]}
    assert "tenant_dispute" in categories


def test_qa_ask_hits_air_conditioner_saving(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("ELECTRICITY_KB_PATH", str(tmp_path / "qa-ac.db"))
    res = client.post(
        "/api/v1/qa/ask",
        json={
            "question": "空调 怎么省电 比较有效",
            "ledger_summary": {},
            "devices": [{"name": "AIR_CONDITIONER_INVERTER", "monthly_yuan": 210}],
            "top_k": 5,
        },
    )
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["answer_mode"] == "knowledge_found"
    categories = {item["category"] for item in body["retrieved_contexts"]}
    assert "air_conditioner_saving" in categories


def test_qa_ask_no_match_returns_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ELECTRICITY_KB_PATH", str(tmp_path / "qa-empty.db"))
    res = client.post(
        "/api/v1/qa/ask",
        json={
            "question": "zzzz qqqq yyyyy xxxxx uniquekeyword",
            "ledger_summary": {},
            "devices": [],
            "top_k": 5,
        },
    )
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["answer_mode"] in {"no_match", "fallback"}
    assert body["retrieved_contexts"] == []
    assert isinstance(body["fallback_answer"], str)
    assert body["fallback_answer"]


def test_qa_ask_contract_fields(client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ELECTRICITY_KB_PATH", str(tmp_path / "qa-contract.db"))
    res = client.post(
        "/api/v1/qa/ask",
        json={
            "question": "热水器 省电",
            "ledger_summary": {},
            "devices": [],
            "top_k": 3,
        },
    )
    body = res.json()
    assert res.status_code == 200
    for key in [
        "success",
        "answer_mode",
        "question",
        "retrieved_contexts",
        "fallback_reason",
        "observability",
    ]:
        assert key in body
    assert "query" in body["observability"]
    assert "matched_count" in body["observability"]
    assert "elapsed_ms" in body["observability"]
