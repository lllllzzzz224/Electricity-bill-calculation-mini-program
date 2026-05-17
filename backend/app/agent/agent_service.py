from __future__ import annotations

import json
import logging
import os
import uuid
from time import perf_counter
from typing import Optional

from .deepseek_provider import DeepseekProvider
from .insight_schema import AgentInsightsOutput, AgentInsightsRequest, build_rule_fallback
from .mock_provider import MockProvider
from .prompt_builder import build_agent_prompt
from .provider_base import AgentProvider, ProviderCallError, ProviderConfigError, ProviderContext
from .xiaomi_provider import XiaomiProvider

DEFAULT_PROVIDER = "mock"
DEFAULT_TEMPERATURE = 0.3
LOGGER = logging.getLogger(__name__)


class AgentService:
    def __init__(self) -> None:
        self.provider_name = os.getenv("LLM_PROVIDER", DEFAULT_PROVIDER).strip().lower() or DEFAULT_PROVIDER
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
        )

        if self._provider_error:
            fallback_used = True
            error_code = "PROVIDER_CONFIG_ERROR"
            result = build_rule_fallback(req.rule_insights, f"provider config error: {self._provider_error}")
            result = _apply_rule_guardrails(result, req)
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
                model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash"),
            )
        return MockProvider()

    def _resolve_model(self) -> str:
        if self.provider_name == "xiaomi":
            return os.getenv("XIAOMI_MODEL", "")
        if self.provider_name == "deepseek":
            return os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
        return "mock-local"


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
    text = " ".join(
        [
            output.headline,
            output.summary,
            *output.insights,
            *output.actions,
            *output.warnings,
            *output.confidence_notes,
        ]
    ).lower()
    banned_phrases = (
        "recalculate monthly",
        "重新计算本月电费",
        "重算本月",
        "monthly_yuan=",
        "monthly_kwh=",
        "按功率公式重算",
    )
    return any(x in text for x in banned_phrases)


def _apply_rule_guardrails(output: AgentInsightsOutput, req: AgentInsightsRequest) -> AgentInsightsOutput:
    devices = req.devices or []
    low_conf = [
        str(d.get("name") or d.get("id") or "unknown")
        for d in devices
        if (d.get("confidence") is not None and _safe_float(d.get("confidence")) is not None and _safe_float(d.get("confidence")) < 0.7)
        or str(d.get("risk_level") or "").lower() == "unknown"
    ]
    if low_conf:
        output.warnings.append(f"Low-confidence devices require manual review: {', '.join(low_conf[:3])}")

    high_cost = _highest_cost_device(devices)
    if high_cost is not None:
        label = str(high_cost.get("name") or high_cost.get("id") or "device")
        if not any("cost_killer" in x for x in output.insights):
            output.insights.append(f"cost_killer: {label} is currently the top electricity cost driver.")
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
