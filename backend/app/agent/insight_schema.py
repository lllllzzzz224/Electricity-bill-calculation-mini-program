from __future__ import annotations

from typing import Any, Dict, List

from pydantic import BaseModel, ConfigDict, Field


class AgentInsightsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headline: str
    summary: str
    insights: List[str] = Field(default_factory=list)
    actions: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    confidence_notes: List[str] = Field(default_factory=list)


class AgentInsightsRequest(BaseModel):
    ledger_summary: Dict[str, Any]
    devices: List[Dict[str, Any]]
    rule_insights: List[str] = Field(default_factory=list)
    tenant_context: Dict[str, Any] = Field(default_factory=dict)


def build_rule_fallback(rule_insights: List[str], reason: str) -> AgentInsightsOutput:
    hints = rule_insights[:4] if rule_insights else ["No rule insights available. Please enrich ledger data first."]
    return AgentInsightsOutput(
        headline="Rule-based diagnosis",
        summary="LLM is unavailable, fallback to rule insights.",
        insights=hints,
        actions=["Prioritize high-risk and high-cost devices, then observe bill trend for one week."],
        warnings=[reason],
        confidence_notes=["Advisory output only. No bill recalculation is performed."],
    )
