from __future__ import annotations

import json
import logging
import os
import uuid
from time import perf_counter
from typing import Optional

from .deepseek_provider import DeepseekProvider
from .insight_schema import AgentInsightsOutput, AgentInsightsRequest, EvidenceItem, build_rule_fallback
from .mock_provider import MockProvider
from .prompt_builder import build_agent_prompt
from .provider_base import AgentProvider, ProviderCallError, ProviderConfigError, ProviderContext
from .xiaomi_provider import XiaomiProvider

DEFAULT_PROVIDER = "mock"
DEFAULT_TEMPERATURE = 0.3
LOGGER = logging.getLogger(__name__)
DEVICE_TYPE_CN = {
    "AIR_CONDITIONER_INVERTER": "空调",
    "REFRIGERATOR": "冰箱",
    "WASHING_MACHINE": "洗衣机",
    "ELECTRIC_WATER_HEATER": "电热水器",
    "COOKING_HEATING": "厨房/加热电器",
    "HAIR_DRYER": "吹风机",
    "CUSTOM": "自定义电器",
}


class AgentService:
    def __init__(self) -> None:
        self.provider_name = _resolve_provider_name()
        self.temperature = _resolve_temperature(os.getenv("LLM_TEMPERATURE"))
        self._provider_error: Optional[str] = None
        try:
            self._provider = self._build_provider(self.provider_name)
        except ProviderConfigError as exc:
            self._provider = MockProvider()
            self._provider_error = str(exc)
        self._provider_ctx = ProviderContext(model=self._resolve_model(), temperature=self.temperature)

    def generate_insights(self, req: AgentInsightsRequest) -> AgentInsightsOutput:
        request_id = f"agent-{uuid.uuid4().hex[:10]}"
        started = perf_counter()
        fallback_used = False
        error_code: Optional[str] = None
        prompt = build_agent_prompt(
            ledger_summary=req.ledger_summary,
            devices=req.devices,
            rule_insights=req.rule_insights,
            tenant_context=req.tenant_context,
            retrieved_contexts=req.retrieved_contexts,
        )

        if self._provider_error:
            fallback_used = True
            error_code = "PROVIDER_CONFIG_ERROR"
            result = build_rule_fallback(req.rule_insights, f"provider config error: {self._provider_error}")
            result = _apply_rule_guardrails(result, req)
            result.debug.provider = "fallback"
            result.debug.fallback_used = True
            result.debug.temperature = round(self.temperature, 3)
            self._log_call(request_id, started, fallback_used, error_code)
            return result

        try:
            raw = self._provider.generate_json(prompt, self._provider_ctx)
            parsed = AgentInsightsOutput.model_validate(json.loads(raw))
            if _contains_recalc_behavior(parsed):
                fallback_used = True
                error_code = "NO_RECALC_VIOLATION"
                result = build_rule_fallback(req.rule_insights, "LLM output violates no-recalculation rule")
            else:
                result = parsed
        except ProviderConfigError as exc:
            fallback_used = True
            error_code = "PROVIDER_CONFIG_ERROR"
            result = build_rule_fallback(req.rule_insights, f"provider config error: {exc}")
        except ProviderCallError as exc:
            fallback_used = True
            error_code = "PROVIDER_CALL_ERROR"
            result = build_rule_fallback(req.rule_insights, f"provider call failed: {exc}")
        except json.JSONDecodeError as exc:
            fallback_used = True
            error_code = "PROVIDER_INVALID_JSON"
            result = build_rule_fallback(req.rule_insights, f"provider output invalid json: {exc}")
        except Exception as exc:
            fallback_used = True
            error_code = "PROVIDER_OUTPUT_INVALID"
            result = build_rule_fallback(req.rule_insights, f"provider output invalid: {exc}")

        result = _apply_rule_guardrails(result, req)
        result.debug.provider = "fallback" if fallback_used else self.provider_name
        result.debug.fallback_used = fallback_used
        result.debug.temperature = round(self.temperature, 3)
        self._log_call(request_id, started, fallback_used, error_code)
        return result

    def _log_call(self, request_id: str, started: float, fallback_used: bool, error_code: Optional[str]) -> None:
        elapsed_ms = round((perf_counter() - started) * 1000.0, 2)
        LOGGER.info(
            "agent_insights_call",
            extra={
                "request_id": request_id,
                "provider": self.provider_name,
                "model": self._provider_ctx.model,
                "elapsed_ms": elapsed_ms,
                "fallback_used": fallback_used,
                "error_code": error_code,
            },
        )

    def _build_provider(self, name: str) -> AgentProvider:
        if name == "mock":
            return MockProvider()
        if name == "xiaomi":
            return XiaomiProvider(
                api_key=os.getenv("XIAOMI_API_KEY", ""),
                base_url=os.getenv("XIAOMI_BASE_URL", ""),
                model=os.getenv("XIAOMI_MODEL", ""),
            )
        if name == "deepseek":
            return DeepseekProvider(
                api_key=os.getenv("DEEPSEEK_API_KEY", ""),
                base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
                model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
            )
        return MockProvider()

    def _resolve_model(self) -> str:
        if self.provider_name == "xiaomi":
            return os.getenv("XIAOMI_MODEL", "")
        if self.provider_name == "deepseek":
            return os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        return "mock-local"


def _resolve_provider_name() -> str:
    raw = os.getenv("AGENT_PROVIDER")
    if raw is None or not raw.strip():
        raw = os.getenv("LLM_PROVIDER", DEFAULT_PROVIDER)
    return raw.strip().lower() or DEFAULT_PROVIDER


def _resolve_temperature(raw: Optional[str]) -> float:
    if raw is None or not raw.strip():
        return DEFAULT_TEMPERATURE
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TEMPERATURE
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _contains_recalc_behavior(output: AgentInsightsOutput) -> bool:
    parts = [
        output.verdict.title,
        output.verdict.one_sentence,
        output.cost_killer.reason,
        output.tenant_script,
        output.confidence_note,
        output.suspect_summary or "",
        output.wattson_status or "",
    ]
    parts.extend(f"{item.label} {item.value} {item.reason}" for item in output.evidence)
    parts.extend(f"{item.action} {item.why}" for item in output.next_actions)
    parts.extend(f"{item.title} {item.used_for}" for item in output.rag_references)
    if output.qa_answers:
        parts.extend(f"{k} {v}" for k, v in output.qa_answers.items())
    if output.communication_scripts is not None:
        parts.extend(
            [
                output.communication_scripts.landlord,
                output.communication_scripts.roommate,
                output.communication_scripts.self_check,
            ]
        )
    text = " ".join(parts).lower()
    banned_phrases = (
        "recalculate monthly",
        "recalculate electricity bill",
        "monthly_yuan=",
        "monthly_kwh=",
        "set monthly_kwh",
    )
    return any(needle in text for needle in banned_phrases)


def _append_confidence_note(current: str, addition: str) -> str:
    cur = (current or "").strip()
    extra = (addition or "").strip()
    if not extra:
        return cur
    if not cur:
        return extra
    if extra.lower() in cur.lower():
        return cur
    return f"{cur} {extra}"


def _apply_rule_guardrails(output: AgentInsightsOutput, req: AgentInsightsRequest) -> AgentInsightsOutput:
    devices = req.devices or []
    low_conf = [
        str(d.get("name") or d.get("id") or "unknown")
        for d in devices
        if (d.get("confidence") is not None and _safe_float(d.get("confidence")) is not None and _safe_float(d.get("confidence")) < 0.7)
        or str(d.get("risk_level") or "").lower() == "unknown"
        or str(d.get("diagnosis_mode") or "").lower() in {"needs_review", "needs_user_input", "fallback"}
    ]

    if low_conf:
        output.mode = "investigate"
        output.confidence_note = _append_confidence_note(
            output.confidence_note,
            f"建议复核铭牌参数（低置信设备：{', '.join(low_conf[:3])}）。",
        )
    elif output.mode is None:
        output.mode = "reliable"

    high_cost = _highest_cost_device(devices)
    if high_cost is not None:
        label = _display_device_name(high_cost)
        monthly_yuan = _safe_float(high_cost.get("monthly_yuan"))
        if not output.cost_killer.device_id:
            output.cost_killer.device_id = str(high_cost.get("id") or "")
        if not output.cost_killer.device_name:
            output.cost_killer.device_name = label
        if output.cost_killer.monthly_yuan is None and monthly_yuan is not None:
            output.cost_killer.monthly_yuan = round(monthly_yuan, 2)
        if not output.cost_killer.reason.strip():
            output.cost_killer.reason = f"{label} currently has the highest monthly cost in ledger."
        if not any(item.label == "cost_killer_guardrail" for item in output.evidence):
            output.evidence.append(
                EvidenceItem(
                    label="cost_killer_guardrail",
                    value=f"{label}: {round(monthly_yuan, 2) if monthly_yuan is not None else 'N/A'} yuan/month",
                    reason="Guardrail added from deterministic ledger ranking.",
                )
            )
        output.suspect_summary = output.suspect_summary or (
            f"{label}（约 {round(monthly_yuan, 2) if monthly_yuan is not None else 'N/A'} 元/月）"
        )

    if output.mode == "reliable":
        output.suspect_summary = output.suspect_summary or "已定位可优先排查设备。"
    else:
        output.suspect_summary = output.suspect_summary or "当前建议先排查，不强行下结论。"
    return output


def _highest_cost_device(devices: list[dict]) -> Optional[dict]:
    best = None
    best_cost = -1.0
    for item in devices:
        cost = _safe_float(item.get("monthly_yuan"))
        if cost is not None and cost > best_cost:
            best = item
            best_cost = cost
    return best if best_cost >= 100 else None


def _safe_float(value: object) -> Optional[float]:
    try:
        if value is None:
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _display_device_name(item: dict) -> str:
    raw_name = str(item.get("name") or "").strip()
    raw_type = str(item.get("device_type") or "").strip().upper()
    if raw_name:
        mapped = DEVICE_TYPE_CN.get(raw_name.upper())
        return mapped or raw_name
    if raw_type:
        return DEVICE_TYPE_CN.get(raw_type, raw_type)
    return str(item.get("id") or "设备")
