from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Dict, List, Sequence

from .knowledge_base import KnowledgeChunk


DEVICE_ALIASES: Dict[str, str] = {
    "air_conditioner": "air_conditioner",
    "air_conditioner_inverter": "air_conditioner",
    "AIR_CONDITIONER_INVERTER": "air_conditioner",
    "refrigerator": "refrigerator",
    "REFRIGERATOR": "refrigerator",
    "electric_water_heater": "water_heater",
    "ELECTRIC_WATER_HEATER": "water_heater",
    "water_heater": "water_heater",
    "washing_machine": "washing_machine",
    "WASHING_MACHINE": "washing_machine",
}

DEVICE_HINTS: Dict[str, Sequence[str]] = {
    "air_conditioner": ("空调", "变频", "制冷", "制热", "apf", "eer"),
    "water_heater": ("热水器", "洗澡", "热水", "保温", "加热"),
    "refrigerator": ("冰箱", "冷藏", "冷冻", "24小时", "kwh/24h"),
    "washing_machine": ("洗衣机", "工作周期", "cycle", "每次"),
}

DISPUTE_HINTS: Sequence[str] = ("房东", "租房", "纠纷", "争议", "分摊", "抄表", "单价", "账单")
COMMON_HINTS: Sequence[str] = ("省电", "节能", "电费", "耗电", "高耗电", "建议", "风险")

TARGET_FILE_BOOST: Dict[str, str] = {
    "air_conditioner": "inverter-ac-saving-tips.md",
    "water_heater": "water-heater-saving-tips.md",
}


@dataclass(frozen=True)
class RetrievedChunk:
    source: str
    title: str
    content: str
    score: float


class KeywordRetriever:
    def retrieve(
        self,
        *,
        chunks: Sequence[KnowledgeChunk],
        device_type: str,
        risk_level: str,
        monthly_yuan: float,
        question: str | None,
        tenant_context: str | None,
        top_k: int = 3,
    ) -> List[RetrievedChunk]:
        normalized_device = DEVICE_ALIASES.get(device_type, device_type.lower())
        risk = (risk_level or "").strip().lower()
        q_text = self._normalize_text(" ".join(x for x in [question or "", tenant_context or ""] if x).strip())
        query_tokens = self._extract_tokens(q_text)
        device_tokens = set(DEVICE_HINTS.get(normalized_device, ()))
        common_tokens = set(COMMON_HINTS)

        scored: List[RetrievedChunk] = []
        for chunk in chunks:
            text = self._normalize_text(chunk.combined_text)
            score = 0.0

            if normalized_device in TARGET_FILE_BOOST and chunk.source == TARGET_FILE_BOOST[normalized_device]:
                score += 1.6
            if self._contains_any(q_text, DISPUTE_HINTS) and chunk.source == "tenant-electricity-disputes.md":
                score += 2.0
            if normalized_device == "air_conditioner" and monthly_yuan > 150 and chunk.source == "inverter-ac-saving-tips.md":
                score += 1.2
            if risk == "high" and ("风险" in text or "提醒" in text):
                score += 0.8

            for token in device_tokens:
                if token and token in text:
                    score += 0.35
            for token in common_tokens:
                if token and token in text and token in q_text:
                    score += 0.45
            for token in query_tokens:
                if token and token in text:
                    score += 0.55

            if score > 0:
                scored.append(
                    RetrievedChunk(
                        source=chunk.source,
                        title=chunk.title,
                        content=chunk.content,
                        score=round(score, 4),
                    )
                )

        scored.sort(key=lambda x: x.score, reverse=True)
        return scored[:top_k]

    def _normalize_text(self, text: str) -> str:
        return (text or "").strip().lower()

    def _contains_any(self, text: str, tokens: Sequence[str]) -> bool:
        return any(token in text for token in tokens)

    def _extract_tokens(self, text: str) -> List[str]:
        if not text:
            return []
        raw = re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]{2,8}", text)
        unique: List[str] = []
        seen = set()
        for token in raw:
            if len(token) < 2:
                continue
            if token in seen:
                continue
            seen.add(token)
            unique.append(token)
        return unique[:16]
