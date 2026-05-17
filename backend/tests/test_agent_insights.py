from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.agent import agent_service as svc
from backend.app.agent.mock_provider import MockProvider
from backend.app.agent.prompt_builder import build_agent_prompt
from backend.app.agent.provider_base import ProviderCallError
from backend.app.agent.xiaomi_provider import XiaomiProvider


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def _payload(*, low_confidence: bool = False, high_cost: bool = True) -> dict:
    device_a = {"id": "a", "name": "AC", "monthly_yuan": 160.0 if high_cost else 60.0, "risk_level": "high", "confidence": 0.92}
    if low_confidence:
        device_a["confidence"] = 0.42
        device_a["risk_level"] = "unknown"
    return {
        "ledger_summary": {"device_count": 2, "total_monthly_yuan": 228.5},
        "devices": [
            device_a,
            {"id": "b", "name": "Fridge", "monthly_yuan": 68.5, "risk_level": "medium", "confidence": 0.89},
        ],
        "rule_insights": ["AC cost ratio is high", "Prioritize high-risk devices first"],
        "tenant_context": {"city": "shanghai", "room_type": "shared"},
    }


def test_mock_provider_returns_structured_json(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.delenv("XIAOMI_API_KEY", raising=False)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    for key in ["headline", "summary", "insights", "actions", "warnings", "confidence_notes"]:
        assert key in body
    assert "provider=mock" in body["warnings"]


def test_xiaomi_missing_key_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "xiaomi")
    monkeypatch.delenv("XIAOMI_API_KEY", raising=False)
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com")
    monkeypatch.setenv("XIAOMI_MODEL", "mini")
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["headline"] == "Rule-based diagnosis"
    assert any("provider config error" in x for x in body["warnings"])


def test_provider_exception_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _boom(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise ProviderCallError("mock fail")

    monkeypatch.setattr(MockProvider, "generate_json", _boom)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["headline"] == "Rule-based diagnosis"
    assert "AC cost ratio is high" in body["insights"][0]


def test_provider_invalid_json_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _bad_json(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return "not a json"

    monkeypatch.setattr(MockProvider, "generate_json", _bad_json)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["headline"] == "Rule-based diagnosis"
    assert any("invalid json" in x for x in body["warnings"])


def test_low_confidence_device_generates_warning(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload(low_confidence=True))
    body = res.json()
    assert res.status_code == 200
    assert any("Low-confidence devices require manual review" in x for x in body["warnings"])


def test_high_cost_device_generates_cost_killer_insight(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload(high_cost=True))
    body = res.json()
    assert res.status_code == 200
    assert any("cost_killer:" in x for x in body["insights"])


def test_temperature_default_03(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.delenv("LLM_TEMPERATURE", raising=False)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert "temperature=0.3" in body["warnings"]


def test_prompt_contains_constraints_and_no_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XIAOMI_API_KEY", "SECRET-KEY")
    prompt = build_agent_prompt(
        ledger_summary={"total_monthly_yuan": 123.0},
        devices=[{"id": "a", "confidence": 0.4, "monthly_yuan": 123}],
        rule_insights=["check low confidence"],
        tenant_context={},
    )
    assert "SECRET-KEY" not in prompt
    assert "never recalculate electricity bill numbers" in prompt
    assert "low confidence" in prompt.lower()
    assert "fabricate product prices" in prompt.lower()


def test_llm_cannot_override_monthly_fields(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _bad(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return json.dumps(
            {
                "headline": "Try overwrite",
                "summary": "monthly_yuan=999 should be used",
                "insights": ["recalculate monthly by formula"],
                "actions": ["set monthly_kwh=999"],
                "warnings": [],
                "confidence_notes": [],
            }
        )

    monkeypatch.setattr(MockProvider, "generate_json", _bad)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["headline"] == "Rule-based diagnosis"
    assert any("no-recalculation rule" in x for x in body["warnings"])


def test_agent_endpoint_frontend_shape(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert isinstance(body["headline"], str)
    assert isinstance(body["summary"], str)
    assert isinstance(body["insights"], list)
    assert isinstance(body["actions"], list)
    assert isinstance(body["warnings"], list)
    assert isinstance(body["confidence_notes"], list)


def test_xiaomi_provider_timeout_or_rate_limit_or_non_json_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "xiaomi")
    monkeypatch.setenv("XIAOMI_API_KEY", "k")
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com")
    monkeypatch.setenv("XIAOMI_MODEL", "mini")

    def _raise_call(self: XiaomiProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise ProviderCallError("xiaomi http error: 429")

    monkeypatch.setattr(XiaomiProvider, "generate_json", _raise_call)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["headline"] == "Rule-based diagnosis"


def test_xiaomi_provider_empty_content_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "xiaomi")
    monkeypatch.setenv("XIAOMI_API_KEY", "k")
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com")
    monkeypatch.setenv("XIAOMI_MODEL", "mini")

    def _empty(self: XiaomiProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return ""

    monkeypatch.setattr(XiaomiProvider, "generate_json", _empty)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["headline"] == "Rule-based diagnosis"


def test_agent_call_logs_required_observability_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    captured = {}

    def _capture(msg, extra=None):  # type: ignore[no-untyped-def]
        captured["msg"] = msg
        captured["extra"] = extra

    monkeypatch.setattr(svc.LOGGER, "info", _capture)
    service = svc.AgentService()
    output = service.generate_insights(svc.AgentInsightsRequest.model_validate(_payload()))
    assert output.headline
    assert captured["msg"] == "agent_insights_call"
    extra = captured["extra"]
    for key in ["request_id", "provider", "model", "elapsed_ms", "fallback_used", "error_code"]:
        assert key in extra
