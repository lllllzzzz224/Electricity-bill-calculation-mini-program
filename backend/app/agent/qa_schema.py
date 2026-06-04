from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

AskMode = Literal["direct_answer", "diagnosis", "needs_more_info", "fallback"]


class AgentAskCommunicationScripts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    landlord: str
    roommate: str
    self_note: str


class AgentAskDebug(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = "unknown"
    fallback_used: bool = False
    temperature: Optional[float] = None


class AgentAskContext(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source: str
    title: str
    content: str
    score: float = 0.0


class AgentAskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str
    ledger_summary: Optional[Dict[str, Any]] = None
    devices: List[Dict[str, Any]] = Field(default_factory=list)
    tenant_context: Optional[Dict[str, Any]] = None
    recent_result: Optional[Dict[str, Any]] = None
    top_k: int = Field(default=5, ge=1, le=8)


class AgentAskResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    success: bool = True
    answer: str
    mode: AskMode
    suggested_actions: List[str] = Field(default_factory=list)
    communication_scripts: AgentAskCommunicationScripts
    used_contexts: List[AgentAskContext] = Field(default_factory=list)
    confidence_note: str
    follow_up_questions: List[str] = Field(default_factory=list, max_length=3)
    debug: AgentAskDebug = Field(default_factory=AgentAskDebug)
