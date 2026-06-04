from __future__ import annotations

import os
from pathlib import Path
from time import perf_counter
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from .sqlite_knowledge_base import SQLiteKnowledgeBase


class QaAskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=500)
    ledger_summary: Dict[str, Any] = Field(default_factory=dict)
    devices: List[Dict[str, Any]] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=10)


class QaRetrievedContext(BaseModel):
    id: str
    title: str
    category: str
    content: str
    score: float
    source: str


class QaAskResponse(BaseModel):
    success: bool
    answer_mode: Literal["knowledge_found", "no_match", "fallback"]
    question: str
    retrieved_contexts: List[QaRetrievedContext] = Field(default_factory=list)
    fallback_answer: Optional[str] = None
    fallback_reason: Optional[str] = None
    observability: Dict[str, Any] = Field(default_factory=dict)


class QaService:
    def __init__(self) -> None:
        db_path_raw = os.getenv("ELECTRICITY_KB_PATH", "").strip()
        db_path = None if not db_path_raw else Path(os.path.abspath(db_path_raw))
        self._kb = SQLiteKnowledgeBase(db_path=db_path)

    def ask(self, req: QaAskRequest) -> QaAskResponse:
        started = perf_counter()
        query = self._build_query(req)
        try:
            retrieved = self._kb.search(query=query, top_k=req.top_k, categories=self._pick_categories(req))
        except Exception as exc:
            elapsed_ms = round((perf_counter() - started) * 1000.0, 2)
            return QaAskResponse(
                success=True,
                answer_mode="fallback",
                question=req.question,
                retrieved_contexts=[],
                fallback_answer=self._rule_fallback_answer(req),
                fallback_reason=f"knowledge_query_failed: {exc}",
                observability={
                    "query": query,
                    "matched_count": 0,
                    "elapsed_ms": elapsed_ms,
                },
            )

        contexts = [QaRetrievedContext(**x.__dict__) for x in retrieved]
        elapsed_ms = round((perf_counter() - started) * 1000.0, 2)
        if not contexts:
            return QaAskResponse(
                success=True,
                answer_mode="no_match",
                question=req.question,
                retrieved_contexts=[],
                fallback_answer=self._rule_fallback_answer(req),
                fallback_reason="no_match",
                observability={
                    "query": query,
                    "matched_count": 0,
                    "elapsed_ms": elapsed_ms,
                },
            )

        return QaAskResponse(
            success=True,
            answer_mode="knowledge_found",
            question=req.question,
            retrieved_contexts=contexts,
            fallback_answer=self._rule_fallback_answer(req),
            fallback_reason=None,
            observability={
                "query": query,
                "matched_count": len(contexts),
                "elapsed_ms": elapsed_ms,
            },
        )

    def _build_query(self, req: QaAskRequest) -> str:
        parts: List[str] = [req.question]
        top_device = self._highest_cost_device(req.devices)
        if top_device is not None:
            name = str(top_device.get("name") or top_device.get("device_type") or "").strip()
            risk = str(top_device.get("risk_level") or "").strip()
            if name:
                parts.append(name)
            if risk:
                parts.append(risk)
        tariff = req.ledger_summary.get("landlord_rate_yuan_per_kwh")
        if tariff is not None:
            parts.append("电价")
            parts.append("分摊")
        return " ".join(p for p in parts if p).strip()

    def _pick_categories(self, req: QaAskRequest) -> List[str]:
        text = req.question.lower()
        out: List[str] = []
        if any(x in text for x in ["房东", "纠纷", "分摊", "电价", "室友", "合同"]):
            out.extend(["tenant_dispute", "tariff_and_split_bill", "landlord_roommate_script"])
        if any(x in text for x in ["空调", "制冷", "变频"]):
            out.append("air_conditioner_saving")
        if any(x in text for x in ["热水器", "洗澡", "保温"]):
            out.append("water_heater_saving")
        if any(x in text for x in ["冰箱", "洗衣机", "24小时", "周期"]):
            out.append("refrigerator_washer_common")
        if any(x in text for x in ["ocr", "识别", "模糊", "反光", "看不清", "复核"]):
            out.append("ocr_review")
        if not out:
            out = [
                "tenant_dispute",
                "tariff_and_split_bill",
                "air_conditioner_saving",
                "water_heater_saving",
                "refrigerator_washer_common",
                "ocr_review",
                "landlord_roommate_script",
            ]
        return out

    def _rule_fallback_answer(self, req: QaAskRequest) -> str:
        question = req.question
        if any(x in question for x in ["房东", "纠纷", "分摊", "电价"]):
            return "建议先核对合同电价、抄表周期和分摊规则，再把电表读数与账单截图整理给房东沟通。"
        if "空调" in question:
            return "建议先确认空调是否长时高负载运行，优先检查温度设定、滤网清洁和夜间使用时段。"
        if "热水器" in question:
            return "建议先核对热水器额定功率和每日使用时长，避免全天保温导致额外耗电。"
        return "当前知识库没有命中明确条目，建议先补充设备类型、使用场景和账单争议点再查询。"

    def _highest_cost_device(self, devices: List[Dict[str, Any]]) -> Dict[str, Any] | None:
        best: Dict[str, Any] | None = None
        best_cost = -1.0
        for item in devices:
            try:
                cost = float(item.get("monthly_yuan") or 0.0)
            except (TypeError, ValueError):
                cost = 0.0
            if cost > best_cost:
                best = item
                best_cost = cost
        return best
