from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["low", "medium", "high", "unknown"]
AgentMode = Literal["reliable", "investigate"]


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    severity: Severity
    one_sentence: str


class CostKiller(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_id: Optional[str] = None
    device_name: Optional[str] = None
    monthly_yuan: Optional[float] = None
    share_ratio: Optional[float] = None
    reason: str


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    value: str
    reason: str


class NextAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    priority: int
    action: str
    why: str


class RagReference(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: str
    title: str
    used_for: str


class AgentDebug(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = "unknown"
    fallback_used: bool = False
    temperature: Optional[float] = None


class CommunicationScripts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    landlord: str
    roommate: str
    self_check: str


class AgentInsightsOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdict: Verdict
    cost_killer: CostKiller
    evidence: List[EvidenceItem] = Field(default_factory=list)
    next_actions: List[NextAction] = Field(default_factory=list)
    tenant_script: str
    confidence_note: str
    rag_references: List[RagReference] = Field(default_factory=list)
    debug: AgentDebug = Field(default_factory=AgentDebug)
    # P1-033 扩展：向后兼容
    wattson_status: Optional[str] = None
    mode: Optional[AgentMode] = None
    suspect_summary: Optional[str] = None
    qa_answers: Dict[str, str] = Field(default_factory=dict)
    communication_scripts: Optional[CommunicationScripts] = None


class AgentInsightsRequest(BaseModel):
    ledger_summary: Dict[str, Any]
    devices: List[Dict[str, Any]]
    rule_insights: List[str] = Field(default_factory=list)
    tenant_context: Dict[str, Any] = Field(default_factory=dict)
    retrieved_contexts: List[Dict[str, Any]] = Field(default_factory=list)


def build_rule_fallback(rule_insights: List[str], reason: str) -> AgentInsightsOutput:
    hints = "；".join(rule_insights[:3]) if rule_insights else "当前仅基于账本信息进行排查"
    return AgentInsightsOutput(
        verdict=Verdict(
            title="Wattson 建议先排查",
            severity="unknown",
            one_sentence="这次数据还不够稳定，我先不直接判断哪台最耗电，建议先补齐关键信息。",
        ),
        cost_killer=CostKiller(
            reason="存在低置信度或字段不完整，当前不强行给出单一结论。",
        ),
        evidence=[
            EvidenceItem(label="当前模式", value="需要排查", reason="避免在信息不足时误导用户。"),
            EvidenceItem(label="规则提示", value=hints, reason="结合账本规则确定下一步动作。"),
            EvidenceItem(label="触发原因", value=reason, reason="用于说明为何转入排查模式。"),
        ],
        next_actions=[
            NextAction(priority=1, action="复核设备铭牌功率和型号", why="确认基础字段，避免识别误差影响判断。"),
            NextAction(priority=2, action="连续记录 7 天实际使用时长", why="用真实使用习惯验证电费变化趋势。"),
            NextAction(priority=3, action="和房东确认电价与分摊方式", why="排除账单口径导致的偏差。"),
        ],
        tenant_script="我想先把电费口径核对清楚：电价单价、分摊方式，以及是否可以查看本月电表读数。",
        confidence_note="当前报告属于排查建议，建议优先复核铭牌和使用记录后再下结论。",
        rag_references=[],
        debug=AgentDebug(provider="fallback", fallback_used=True, temperature=None),
        wattson_status="我是 Wattson，先帮你把不确定点排查清楚，再给明确结论。",
        mode="investigate",
        suspect_summary="暂不下结论",
        qa_answers={
            "why_high_bill": "可能由使用时长增加、电价口径变化或关键字段识别不稳定共同导致。",
            "which_suspect": "当前信息不足以稳定定位单一设备，建议先补拍铭牌并记录 7 天使用时长。",
            "is_reliable": "这次结果可靠性一般，建议先复核铭牌功率和型号。",
            "landlord_rate": "可以直接确认：本月电价单价、分摊方式、以及是否能看电表读数。",
            "ac_saving": "空调优先从设定温度、连续运行时长和滤网清洁三个方面优化。",
        },
        communication_scripts=CommunicationScripts(
            landlord="您好，我想核对本月电费口径：电价单价是多少、分摊方式如何计算、是否可以查看本月电表读数。",
            roommate="我先做一周用电记录，不是要指责任何人。我们一起看高耗电设备的使用时段，再决定怎么调整更公平。",
            self_check="本周先复核铭牌功率和型号，连续记录 7 天使用时长，下周对比账单变化再决定下一步。",
        ),
    )
