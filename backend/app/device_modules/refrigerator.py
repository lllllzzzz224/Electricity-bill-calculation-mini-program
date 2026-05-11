from __future__ import annotations

from typing import Dict, List, Optional

from ..ocr import TextLine
from .base import DeviceModule, FieldCandidate, ModuleDecision, UsageContext, pick_best_candidates
from .text_utils import extract_numbers, has_any_keyword, make_candidate, normalize_text


class RefrigeratorModule(DeviceModule):
    device_type = "REFRIGERATOR"
    field_specs: Dict[str, Dict[str, object]] = {
        "daily_kwh_24h": {
            "keywords": ["耗电量", "综合耗电量", "千瓦时/24小时", "kwh/24h", "24小时"],
            "range": (0.05, 10.0),
        }
    }
    template_detectors = ["gb12021.2", "综合耗电量", "24小时", "冷藏室", "冷冻室"]

    def detect_score(self, lines: List[TextLine]) -> float:
        score = 0.0
        for line in lines:
            text = line.text
            if has_any_keyword(text, ["gb12021.2", "24小时", "kwh/24h"]):
                score += 0.28
            if has_any_keyword(text, ["综合耗电量", "冷藏室", "冷冻室", "冰箱"]):
                score += 0.16
        return min(1.0, score)

    def build_candidates(self, lines: List[TextLine], context: Optional[Dict[str, object]] = None) -> List[FieldCandidate]:
        candidates: List[FieldCandidate] = []
        for index, line in enumerate(lines):
            text = normalize_text(line.text)
            has_energy_keyword = has_any_keyword(
                text,
                ["耗电量", "综合耗电量", "千瓦时/24小时", "kwh/24h", "24小时", "24h"],
            )
            numbers = extract_numbers(text)
            for value, _, _ in numbers:
                if not (0.05 <= value <= 10.0):
                    continue
                if has_energy_keyword:
                    score = 0.62 + (line.confidence * 0.30)
                    if has_any_keyword(text, ["24小时", "24h", "kwh/24h"]):
                        score += 0.08
                    candidates.append(
                        make_candidate(
                            "daily_kwh_24h",
                            value,
                            line,
                            index,
                            score=score,
                            label_similarity=0.92,
                            unit_score=1.0,
                            method="fridge_daily_rule",
                        )
                    )
        if context is not None:
            context["template_type"] = "refrigerator_daily"
            context["template_score"] = 0.8 if candidates else 0.0
        return candidates

    def pick_best(self, candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
        return pick_best_candidates(candidates, min_score=min_score)

    def route_algorithm(self, best: Dict[str, FieldCandidate], usage: UsageContext) -> ModuleDecision:
        daily = best.get("daily_kwh_24h")
        if daily is None:
            return ModuleDecision(
                algorithm_path="none",
                power_w=None,
                confidence=0.0,
                source=None,
                match_text=None,
                exact_energy_kwh=None,
                status="rejected",
                message="daily kwh not found in OCR text",
            )

        days = max(usage.days, 1)
        exact_energy = daily.value * float(days)
        power_w = (daily.value / 24.0) * 1000.0
        status = "auto_applied" if daily.score >= 0.78 else "needs_confirmation"
        message = "ok" if status == "auto_applied" else "low confidence candidate requires confirmation"
        return ModuleDecision(
            algorithm_path="fridge_daily_kwh_24h",
            power_w=power_w,
            confidence=daily.score,
            source="daily_kwh_24h",
            match_text=daily.source_text,
            exact_energy_kwh=exact_energy,
            status=status,
            message=message,
        )

