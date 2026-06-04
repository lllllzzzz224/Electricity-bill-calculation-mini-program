from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.agent import agent_service as svc
from backend.app.agent.deepseek_provider import DeepseekProvider
from backend.app.agent.mock_provider import MockProvider
from backend.app.agent.prompt_builder import build_agent_prompt
from backend.app.agent.provider_base import ProviderCallError
from backend.app.agent.xiaomi_provider import XiaomiProvider


@pytest.fixture(autouse=True)
def _clean_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def _payload(*, low_confidence: bool = False, single_device: bool = False) -> dict:
    device_a = {
        "id": "a",
        "name": "AIR_CONDITIONER_INVERTER",
        "device_type": "AIR_CONDITIONER_INVERTER",
        "monthly_yuan": 160.0,
        "monthly_kwh": 96.0,
        "risk_level": "high",
        "confidence": 0.92,
    }
    if low_confidence:
        device_a["confidence"] = 0.42
        device_a["risk_level"] = "unknown"

    devices = [device_a]
    if not single_device:
        devices.append(
            {
                "id": "b",
                "name": "REFRIGERATOR",
                "device_type": "REFRIGERATOR",
                "monthly_yuan": 68.5,
                "monthly_kwh": 40.2,
                "risk_level": "medium",
                "confidence": 0.89,
            }
        )
    return {
        "ledger_summary": {"device_count": len(devices), "total_monthly_yuan": sum(float(d["monthly_yuan"]) for d in devices)},
        "devices": devices,
        "rule_insights": ["ledger_device_count check", "prioritize highest monthly cost"],
        "tenant_context": {"city": "shanghai"},
    }


def _assert_schema(body: dict) -> None:
    for key in [
        "verdict",
        "cost_killer",
        "evidence",
        "next_actions",
        "tenant_script",
        "confidence_note",
        "rag_references",
        "debug",
    ]:
        assert key in body


def test_agent_mock_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    text = json.dumps(body, ensure_ascii=False)
    assert res.status_code == 200
    _assert_schema(body)
    assert body["debug"]["provider"] == "mock"
    assert body["debug"]["fallback_used"] is False
    assert "AIR_CONDITIONER_INVERTER" not in text
    assert body["mode"] in ["reliable", "investigate"]


def test_provider_config_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "xiaomi")
    monkeypatch.delenv("XIAOMI_API_KEY", raising=False)
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com")
    monkeypatch.setenv("XIAOMI_MODEL", "mini")
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    _assert_schema(body)
    assert body["debug"]["fallback_used"] is True
    assert body["debug"]["provider"] == "fallback"


def test_deepseek_config_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_PROVIDER", "deepseek")
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    _assert_schema(body)
    assert body["debug"]["fallback_used"] is True
    assert body["debug"]["provider"] == "fallback"


def test_agent_provider_env_takes_priority(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("AGENT_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "k")

    def _raise_call(self: DeepseekProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise ProviderCallError("deepseek forced")

    monkeypatch.setattr(DeepseekProvider, "generate_json", _raise_call)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["debug"]["fallback_used"] is True


def test_provider_call_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _boom(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise ProviderCallError("mock fail")

    monkeypatch.setattr(MockProvider, "generate_json", _boom)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    _assert_schema(body)
    assert body["debug"]["fallback_used"] is True


def test_low_confidence_goes_investigate_mode(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload(low_confidence=True))
    body = res.json()
    assert res.status_code == 200
    _assert_schema(body)
    assert body["mode"] == "investigate"
    assert "复核铭牌" in body["confidence_note"]


def test_reliable_mode_has_clear_suspect(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["mode"] == "reliable"
    assert body.get("suspect_summary")


def test_single_device_wording(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload(single_device=True))
    body = res.json()
    text = json.dumps(body, ensure_ascii=False)
    assert res.status_code == 200
    assert "单设备" not in text or "对比多个设备" not in text


def test_prompt_constraint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XIAOMI_API_KEY", "SECRET-KEY")
    prompt = build_agent_prompt(
        ledger_summary={"total_monthly_yuan": 123.0},
        devices=[{"id": "a", "device_type": "AIR_CONDITIONER_INVERTER", "confidence": 0.4, "monthly_yuan": 123, "monthly_kwh": 88}],
        rule_insights=["check low confidence"],
        tenant_context={},
    )
    assert "SECRET-KEY" not in prompt
    assert "Do not recalculate bill numbers" in prompt
    assert "不要重新计算电费" in prompt
    assert "monthly_yuan" in prompt
    assert "monthly_kwh" in prompt
    assert "88" in prompt
    assert "空调" in prompt
    assert "如果 OCR 置信度低" in prompt


def test_recalc_violation_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _bad(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return json.dumps(
            {
                "verdict": {"title": "bad", "severity": "high", "one_sentence": "monthly_yuan=999"},
                "cost_killer": {"reason": "recalculate monthly"},
                "evidence": [{"label": "x", "value": "monthly_kwh=999", "reason": "x"}],
                "next_actions": [{"priority": 1, "action": "set monthly_kwh=999", "why": "x"}],
                "tenant_script": "x",
                "confidence_note": "x",
                "rag_references": [],
                "debug": {"provider": "mock", "fallback_used": False},
            }
        )

    monkeypatch.setattr(MockProvider, "generate_json", _bad)
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert body["debug"]["fallback_used"] is True


def test_agent_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    captured = {}

    def _capture(msg, extra=None):  # type: ignore[no-untyped-def]
        captured["msg"] = msg
        captured["extra"] = extra

    monkeypatch.setattr(svc.LOGGER, "info", _capture)
    service = svc.AgentService()
    _ = service.generate_insights(svc.AgentInsightsRequest.model_validate(_payload()))
    assert captured["msg"] == "agent_insights_call"
    for key in ["request_id", "provider", "model", "elapsed_ms", "fallback_used", "error_code"]:
        assert key in captured["extra"]


def test_xiaomi_timeout_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "xiaomi")
    monkeypatch.setenv("XIAOMI_API_KEY", "k")
    monkeypatch.setenv("XIAOMI_BASE_URL", "https://example.com")
    monkeypatch.setenv("XIAOMI_MODEL", "mini")

    def _raise_call(self: XiaomiProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise ProviderCallError("xiaomi http error: 429")

    monkeypatch.setattr(XiaomiProvider, "generate_json", _raise_call)
    res = client.post("/api/v1/agent/insights", json=_payload())
    assert res.status_code == 200
    assert res.json()["debug"]["fallback_used"] is True


def test_qa_and_communication_scripts_exist(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/insights", json=_payload())
    body = res.json()
    assert res.status_code == 200
    assert "qa_answers" in body
    assert "why_high_bill" in body["qa_answers"]
    assert "communication_scripts" in body
    assert "landlord" in body["communication_scripts"]
    assert "roommate" in body["communication_scripts"]
    assert "self_check" in body["communication_scripts"]
