from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.agent.deepseek_provider import DeepseekProvider
from backend.app.agent.mock_provider import MockProvider
from backend.app.agent.prompt_builder import build_agent_qa_prompt
from backend.app.agent.provider_base import ProviderCallError


@pytest.fixture(autouse=True)
def _clean_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)


@pytest.fixture
def client() -> TestClient:
    return TestClient(main.app)


def _devices(*, low_conf: bool = False) -> list[dict]:
    a = {
        "id": "a",
        "name": "AIR_CONDITIONER_INVERTER",
        "device_type": "AIR_CONDITIONER_INVERTER",
        "monthly_yuan": 220.0,
        "monthly_kwh": 120.0,
        "confidence": 0.92,
        "risk_level": "high",
        "diagnosis_mode": "confident",
    }
    b = {
        "id": "b",
        "name": "REFRIGERATOR",
        "device_type": "REFRIGERATOR",
        "monthly_yuan": 80.0,
        "monthly_kwh": 45.0,
        "confidence": 0.9,
        "risk_level": "medium",
        "diagnosis_mode": "confident",
    }
    if low_conf:
        a["confidence"] = 0.4
        a["risk_level"] = "unknown"
        a["diagnosis_mode"] = "needs_review"
    return [a, b]


def _payload(question: str, *, low_conf: bool = False) -> dict:
    return {
        "question": question,
        "ledger_summary": {"device_count": 2, "total_monthly_yuan": 300.0},
        "devices": _devices(low_conf=low_conf),
        "tenant_context": {"city": "shanghai"},
        "recent_result": {"request_id": "req-123"},
        "top_k": 3,
    }


def _saving_payload(question: str = "怎么省电费？") -> dict:
    return {
        "question": question,
        "ledger_summary": {"device_count": 3, "total_monthly_yuan": 462.0},
        "devices": [
            {
                "id": "heater",
                "name": "ELECTRIC_WATER_HEATER",
                "device_type": "ELECTRIC_WATER_HEATER",
                "monthly_yuan": 220.0,
                "monthly_kwh": 125.0,
                "confidence": 0.94,
                "risk_level": "high",
                "diagnosis_mode": "confident",
            },
            {
                "id": "ac",
                "name": "AIR_CONDITIONER_INVERTER",
                "device_type": "AIR_CONDITIONER_INVERTER",
                "monthly_yuan": 218.0,
                "monthly_kwh": 123.0,
                "confidence": 0.76,
                "risk_level": "high",
                "diagnosis_mode": "confident",
            },
            {
                "id": "fridge",
                "name": "REFRIGERATOR",
                "device_type": "REFRIGERATOR",
                "monthly_yuan": 24.0,
                "monthly_kwh": 13.0,
                "confidence": 0.91,
                "risk_level": "low",
                "diagnosis_mode": "confident",
            },
        ],
        "tenant_context": {"city": "shanghai"},
        "recent_result": None,
        "top_k": 3,
    }


def _assert_frozen_schema(body: dict) -> None:
    for key in [
        "success",
        "mode",
        "answer",
        "suggested_actions",
        "communication_scripts",
        "used_contexts",
        "confidence_note",
        "follow_up_questions",
        "debug",
    ]:
        assert key in body
    assert body["mode"] in ["direct_answer", "diagnosis", "needs_more_info", "fallback"]
    assert isinstance(body["suggested_actions"], list)
    assert len(body["suggested_actions"]) <= 3
    assert isinstance(body["follow_up_questions"], list)
    assert len(body["follow_up_questions"]) <= 3
    scripts = body["communication_scripts"]
    assert set(scripts.keys()) == {"landlord", "roommate", "self_note"}
    for legacy_key in ["reply", "content", "actions", "scripts", "summary"]:
        assert legacy_key not in body


def test_landlord_dispute_intent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_payload("房东收 1.5 元一度合理吗？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["communication_scripts"]["landlord"].strip() != ""
    assert not any("OCR" in x or "铭牌" in x for x in body["suggested_actions"])
    for ctx in body["used_contexts"]:
        assert ".md" not in str(ctx.get("source", ""))
        assert ".md" not in str(ctx.get("title", ""))


def test_roommate_split_intent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_payload("我怎么跟室友说电费分摊？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["communication_scripts"]["roommate"].strip() != ""


def test_ocr_review_intent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_payload("这个 OCR 识别不准我怎么办？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["mode"] == "needs_more_info" or ("复核" in body["confidence_note"] or "不适合直接下确定结论" in body["confidence_note"])


def test_ac_weather_advice_intent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_payload("天气这么热空调开多少度省电？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    text = f"{body['answer']} {body['confidence_note']}"
    assert "未读取实时天气" in text or "未接入实时天气" in text or "如果今天气温较高" in text


def test_ac_cost_high_with_8h_usage(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_payload("空调每天 8 小时为什么这么贵？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    actions_text = " ".join(body["suggested_actions"])
    assert "功率" in actions_text
    assert "7 天" in actions_text or "7天" in actions_text


def test_water_heater_2000w_question(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_payload("热水器 2000W 一天开多久会很贵？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert "热水器" in body["answer"]
    actions_text = " ".join(body["suggested_actions"])
    assert "时长" in actions_text or "记录" in actions_text
    assert "功率" in actions_text


def test_out_of_scope_no_provider_call(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _boom(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise AssertionError("provider should not be called for out_of_scope")

    monkeypatch.setattr(MockProvider, "generate_json", _boom)
    res = client.post("/api/v1/agent/ask", json=_payload("帮我写一篇小说"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["mode"] in ["fallback", "needs_more_info"]


def test_low_confidence_path(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_payload("哪个设备最可疑？", low_conf=True))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["mode"] == "needs_more_info"


def test_provider_failure_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")

    def _boom(self: MockProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        raise ProviderCallError("mock fail")

    monkeypatch.setattr(MockProvider, "generate_json", _boom)
    res = client.post("/api/v1/agent/ask", json=_payload("房东收 1.5 元一度合理吗？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["debug"]["fallback_used"] is True


def test_deepseek_without_key_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_PROVIDER", "deepseek")
    res = client.post("/api/v1/agent/ask", json=_payload("怎么省电？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["debug"]["fallback_used"] is True
    assert body["debug"]["provider"] == "fallback"


def test_deepseek_valid_json_is_used(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    def _ok(self: DeepseekProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return """
        {
          "answer": "先结论：基于账本里空调约 220 元/月，建议优先做温度和时长验证。",
          "mode": "diagnosis",
          "suggested_actions": ["把空调温度上调 1℃ 并记录体感", "连续 7 天记录真实开机时长", "复核制冷季节耗电量字段"],
          "communication_scripts": {"landlord": "", "roommate": "我先记录一周空调时长和温度设置，再看账单变化。", "self_note": "记录温度、模式、时长和账本变化。"},
          "confidence_note": "这是基于当前账本数值的排查建议，不重新计算电费。",
          "follow_up_questions": ["7 天后怎么判断有效？", "先看功率还是时长？"]
        }
        """

    monkeypatch.setattr(DeepseekProvider, "generate_json", _ok)
    res = client.post("/api/v1/agent/ask", json=_payload("空调每天 8 小时为什么这么贵？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["debug"]["provider"] == "deepseek"
    assert body["debug"]["fallback_used"] is False
    assert body["suggested_actions"][0] == "把空调温度上调 1℃ 并记录体感"
    assert "空调时长" in body["communication_scripts"]["roommate"]


def test_deepseek_invalid_json_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    def _bad(self: DeepseekProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return "not json"

    monkeypatch.setattr(DeepseekProvider, "generate_json", _bad)
    res = client.post("/api/v1/agent/ask", json=_payload("怎么省电？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["debug"]["fallback_used"] is True


def test_deepseek_missing_fields_fallback(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    def _missing(self: DeepseekProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return '{"answer": "只有回答，没有动作"}'

    monkeypatch.setattr(DeepseekProvider, "generate_json", _missing)
    res = client.post("/api/v1/agent/ask", json=_payload("怎么省电？"))
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    assert body["debug"]["fallback_used"] is True


def test_saving_advice_actions_are_intent_specific(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    saving = client.post("/api/v1/agent/ask", json=_payload("怎么省电？")).json()
    landlord = client.post("/api/v1/agent/ask", json=_payload("房东收 1.5 元一度合理吗？")).json()
    assert saving["suggested_actions"] != landlord["suggested_actions"]
    assert not any("房东" in action for action in saving["suggested_actions"])


def test_saving_advice_is_device_level_and_actionable(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    res = client.post("/api/v1/agent/ask", json=_saving_payload())
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    text = f"{body['answer']} {' '.join(body['suggested_actions'])}"
    assert "热水器" in text
    assert "空调" in text
    assert "保温" in text or "集中洗浴" in text
    assert "26-27" in text or "温度上调" in text
    assert "持续观察" not in body["answer"]


def test_weak_deepseek_saving_answer_is_replaced(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    def _weak(self: DeepseekProvider, prompt: str, ctx):  # type: ignore[no-untyped-def]
        return """
        {
          "answer": "根据账单数据，电热水器和空调是耗电大户，建议优先从这两类设备入手节电。",
          "mode": "diagnosis",
          "suggested_actions": ["优先从耗电大户入手", "持续观察账单变化"],
          "communication_scripts": {"landlord": "", "roommate": "", "self_note": "持续观察。"},
          "confidence_note": "建议先做小幅调整并持续观察。",
          "follow_up_questions": ["怎么省电？"]
        }
        """

    monkeypatch.setattr(DeepseekProvider, "generate_json", _weak)
    res = client.post("/api/v1/agent/ask", json=_saving_payload())
    body = res.json()
    assert res.status_code == 200
    _assert_frozen_schema(body)
    text = f"{body['answer']} {' '.join(body['suggested_actions'])}"
    assert body["debug"]["provider"] == "deepseek"
    assert "热水器" in text
    assert "保温" in text or "集中洗浴" in text
    assert "空调" in text
    assert "26-27" in text or "温度上调" in text
    assert "耗电大户，建议优先" not in body["answer"]


def test_actions_and_scripts_change_by_intent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    landlord = client.post("/api/v1/agent/ask", json=_payload("房东收 1.5 元一度合理吗？")).json()
    roommate = client.post("/api/v1/agent/ask", json=_payload("我怎么跟室友说电费分摊？")).json()
    ocr = client.post("/api/v1/agent/ask", json=_payload("这个 OCR 识别不准，我怎么办？")).json()

    assert landlord["suggested_actions"] != ocr["suggested_actions"]
    assert landlord["communication_scripts"]["landlord"].strip() != ""
    assert roommate["communication_scripts"]["roommate"].strip() != ""
    assert ocr["communication_scripts"]["landlord"].strip() == ""


def test_qa_prompt_has_no_recalc_constraint() -> None:
    prompt = build_agent_qa_prompt(
        question="怎么和房东确认电价？",
        ledger_summary={"total_monthly_yuan": 300.0},
        devices=[
            {
                "name": "AIR_CONDITIONER_INVERTER",
                "device_type": "AIR_CONDITIONER_INVERTER",
                "monthly_yuan": 220.0,
                "monthly_kwh": 120.0,
                "diagnosis_mode": "needs_review",
                "confidence": 0.4,
            }
        ],
        tenant_context={"city": "shanghai"},
        recent_result={"request_id": "req-123"},
        retrieved_contexts=[],
        top_k=3,
    )
    assert "Do not recalculate electricity bills or kWh" in prompt
    assert "不要重新计算电费" in prompt
    assert "220.0" in prompt
    assert "120.0" in prompt
    assert "怎么和房东确认电价？" in prompt
    assert "device_name_cn" in prompt
    assert "空调" in prompt
    assert "如果 OCR 置信度低" in prompt
