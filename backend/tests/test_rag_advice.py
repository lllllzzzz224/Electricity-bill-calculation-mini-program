from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.agent.mock_provider import MockProvider
from backend.app.agent.provider_base import ProviderCallError


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def _payload(**overrides) -> dict:
    base = {
        "device_type": "air_conditioner",
        "monthly_yuan": 188.0,
        "monthly_kwh": 126.5,
        "risk_level": "high",
        "question": "空调怎么省电，电费太高",
        "city": "shanghai",
        "tenant_context": {"room_type": "shared"},
    }
    base.update(overrides)
    return base


def test_rag_retrieves_inverter_ac_tips(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/rag/advice", json=_payload())
    body = res.json()

    assert res.status_code == 200
    assert body["success"] is True
    sources = [x["source"] for x in body["retrieved_contexts"]]
    assert "inverter-ac-saving-tips.md" in sources


def test_rag_retrieves_tenant_dispute_knowledge(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post(
        "/api/v1/rag/advice",
        json=_payload(
            device_type="custom_unknown",
            monthly_yuan=80.0,
            risk_level="medium",
            question="和房东有电费纠纷，分摊规则不透明怎么处理",
        ),
    )
    body = res.json()

    assert res.status_code == 200
    assert body["success"] is True
    sources = [x["source"] for x in body["retrieved_contexts"]]
    assert "tenant-electricity-disputes.md" in sources


def test_rag_no_match_returns_empty_context_and_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post(
        "/api/v1/rag/advice",
        json=_payload(
            device_type="x_unknown",
            monthly_yuan=30.0,
            monthly_kwh=18.0,
            risk_level="low",
            question="qwerty asdfgh zxcvbn",
            tenant_context={},
        ),
    )
    body = res.json()

    assert res.status_code == 200
    assert body["success"] is True
    assert body["retrieved_contexts"] == []
    assert body["fallback_used"] is True
    assert any("当前知识库不足" in x for x in body["warnings"])


def test_rag_llm_failure_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _boom(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise ProviderCallError("mock fail")

    monkeypatch.setattr(MockProvider, "generate_json", _boom)
    res = client.post("/api/v1/rag/advice", json=_payload())
    body = res.json()

    assert res.status_code == 200
    assert body["success"] is True
    assert body["fallback_used"] is True
    assert len(body["retrieved_contexts"]) >= 1
    assert body["headline"] == "Rule-based RAG advice"


def test_rag_response_schema(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/rag/advice", json=_payload())
    body = res.json()

    assert res.status_code == 200
    for key in ["success", "retrieved_contexts", "headline", "summary", "actions", "warnings", "provider", "fallback_used"]:
        assert key in body
    assert isinstance(body["retrieved_contexts"], list)
    assert isinstance(body["actions"], list)
    assert isinstance(body["warnings"], list)
    assert isinstance(body["provider"], str)


def test_rag_response_does_not_expose_api_key(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("XIAOMI_API_KEY", "SECRET-KEY-123")
    res = client.post("/api/v1/rag/advice", json=_payload())
    body = res.json()
    text = json.dumps(body, ensure_ascii=False)

    assert res.status_code == 200
    assert "SECRET-KEY-123" not in text
