from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

from ..agent.deepseek_provider import DeepseekProvider
from ..agent.mock_provider import MockProvider
from ..agent.provider_base import AgentProvider, ProviderCallError, ProviderConfigError, ProviderContext
from ..agent.xiaomi_provider import XiaomiProvider
from .knowledge_base import MarkdownKnowledgeBase
from .retriever import KeywordRetriever, RetrievedChunk

DEFAULT_PROVIDER = "mock"
DEFAULT_TEMPERATURE = 0.3


class RagAdviceRequest(BaseModel):
    device_type: str
    monthly_yuan: float = Field(..., ge=0)
    monthly_kwh: float = Field(..., ge=0)
    risk_level: str = "unknown"
    question: Optional[str] = None
    city: Optional[str] = None
    tenant_context: Dict[str, Any] = Field(default_factory=dict)


class RetrievedContextModel(BaseModel):
    source: str
    title: str
    content: str
    score: float


class RagAdviceResponse(BaseModel):
    success: bool
    retrieved_contexts: List[RetrievedContextModel] = Field(default_factory=list)
    headline: str
    summary: str
    actions: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    provider: str
    fallback_used: bool = False


class RagAdviceLLMOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    headline: str
    summary: str
    actions: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


class RagAdviceService:
    def __init__(
        self,
        *,
        knowledge_base: MarkdownKnowledgeBase | None = None,
        retriever: KeywordRetriever | None = None,
    ) -> None:
        self.provider_name = os.getenv("LLM_PROVIDER", DEFAULT_PROVIDER).strip().lower() or DEFAULT_PROVIDER
        self.temperature = _resolve_temperature(os.getenv("LLM_TEMPERATURE"))
        self._provider_error: Optional[str] = None
        try:
            self._provider = self._build_provider(self.provider_name)
        except ProviderConfigError as exc:
            self._provider_error = str(exc)
            self._provider = MockProvider()
        self._provider_ctx = ProviderContext(model=self._resolve_model(), temperature=self.temperature)
        self._kb = knowledge_base or MarkdownKnowledgeBase()
        self._retriever = retriever or KeywordRetriever()

    def generate(self, req: RagAdviceRequest) -> RagAdviceResponse:
        chunks = self._kb.load_chunks()
        merged_tenant = _to_tenant_text(req.tenant_context, req.city)
        retrieved = self._retriever.retrieve(
            chunks=chunks,
            device_type=req.device_type,
            risk_level=req.risk_level,
            monthly_yuan=req.monthly_yuan,
            question=req.question,
            tenant_context=merged_tenant,
            top_k=3,
        )
        contexts = [RetrievedContextModel(**x.__dict__) for x in retrieved]

        if not contexts:
            fallback = self._fallback_from_rules(req, contexts, reason="knowledge_base_insufficient")
            fallback.warnings.append("当前知识库不足")
            return fallback

        if self._provider_error:
            return self._fallback_from_rules(req, contexts, reason=f"provider config error: {self._provider_error}")

        prompt = self._build_prompt(req=req, contexts=contexts)
        try:
            raw = self._provider.generate_json(prompt, self._provider_ctx)
            parsed = RagAdviceLLMOutput.model_validate(json.loads(raw))
            if _contains_recalc_behavior(parsed):
                return self._fallback_from_rules(req, contexts, reason="LLM output violates no-recalculation rule")
            return RagAdviceResponse(
                success=True,
                retrieved_contexts=contexts,
                headline=parsed.headline,
                summary=parsed.summary,
                actions=parsed.actions[:5],
                warnings=parsed.warnings[:5],
                provider=self.provider_name,
                fallback_used=False,
            )
        except (ProviderCallError, ProviderConfigError, json.JSONDecodeError, ValueError, TypeError) as exc:
            return self._fallback_from_rules(req, contexts, reason=f"provider failed: {exc}")

    def _fallback_from_rules(
        self,
        req: RagAdviceRequest,
        contexts: List[RetrievedContextModel],
        *,
        reason: str,
    ) -> RagAdviceResponse:
        actions = [
            "先固定一周使用策略，再观察同条件账单变化。",
            "优先排查高风险设备的运行时长与温控设置。",
        ]
        if req.device_type.lower() in {"air_conditioner", "air_conditioner_inverter"}:
            actions.insert(0, "空调避免频繁开关机，先快调后稳态运行。")
        if req.device_type.lower() in {"electric_water_heater", "water_heater"}:
            actions.insert(0, "热水器按时段启停，避免全天高温保温。")

        warnings = [reason, "建议基于检索片段执行，不重新计算电费。"]
        if not contexts:
            warnings.append("当前知识库不足")

        return RagAdviceResponse(
            success=True,
            retrieved_contexts=contexts,
            headline="Rule-based RAG advice",
            summary="LLM unavailable or constrained; fallback advice is generated from lightweight rules.",
            actions=actions[:5],
            warnings=warnings[:5],
            provider=self.provider_name,
            fallback_used=True,
        )

    def _build_prompt(self, *, req: RagAdviceRequest, contexts: List[RetrievedContextModel]) -> str:
        payload = {
            "request": {
                "device_type": req.device_type,
                "monthly_yuan": req.monthly_yuan,
                "monthly_kwh": req.monthly_kwh,
                "risk_level": req.risk_level,
                "question": req.question,
                "city": req.city,
                "tenant_context": req.tenant_context,
            },
            "retrieved_contexts": [x.model_dump() for x in contexts],
        }
        constraints = [
            "必须基于 retrieved_contexts 回答。",
            "不能编造政策法规。",
            "不能编造具体商品价格。",
            "不能重新计算电费，不要输出任何账单重算公式。",
            "面向租房用户给出可执行建议。",
            "如果知识库不足，必须明确写出：当前知识库不足。",
            "只输出 JSON，键必须是: headline, summary, actions, warnings。",
        ]
        return (
            "Task constraints:\n- "
            + "\n- ".join(constraints)
            + "\n\nInput data (JSON):\n"
            + json.dumps(payload, ensure_ascii=False)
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


def _contains_recalc_behavior(output: RagAdviceLLMOutput) -> bool:
    text = " ".join([output.headline, output.summary, *output.actions, *output.warnings]).lower()
    banned_phrases = (
        "recalculate",
        "monthly_yuan=",
        "monthly_kwh=",
        "重算",
        "重新计算",
        "按功率公式",
    )
    return any(token in text for token in banned_phrases)


def _to_tenant_text(tenant_context: Dict[str, Any], city: Optional[str]) -> str:
    merged: Dict[str, Any] = {}
    merged.update(tenant_context or {})
    if city:
        merged["city"] = city
    try:
        return json.dumps(merged, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(merged)
