from __future__ import annotations

from typing import Dict, List, Optional

from ..ocr import TextLine
from .base import DeviceModule, FieldCandidate, ModuleDecision, NeedsUserInput, UsageContext, pick_best_candidates
from .text_utils import extract_numbers, has_any_keyword, make_candidate, normalize_text


class WashingMachineModule(DeviceModule):
    device_type = "WASHING_MACHINE"
    field_specs: Dict[str, Dict[str, object]] = {
        "kwh_per_cycle": {
            "keywords": ["千瓦时/工作周期", "kwh/cycle", "工作周期", "耗电量", "每周期"],
            "range": (0.05, 8.0),
        }
    }
    template_detectors = ["工作周期", "kwh/cycle", "洗衣机", "洗涤", "脱水"]

    def detect_score(self, lines: List[TextLine]) -> float:
        score = 0.0
        for line in lines:
            text = line.text
            if has_any_keyword(text, ["工作周期", "kwh/cycle", "每周期"]):
                score += 0.30
            if has_any_keyword(text, ["洗衣机", "洗涤", "脱水"]):
                score += 0.16
        return min(1.0, score)

    def build_candidates(self, lines: List[TextLine], context: Optional[Dict[str, object]] = None) -> List[FieldCandidate]:
        candidates: List[FieldCandidate] = []
        for index, line in enumerate(lines):
            text = normalize_text(line.text)
            cycle_keyword = has_any_keyword(text, ["工作周期", "kwh/cycle", "每周期"])
            energy_keyword = has_any_keyword(text, ["耗电量", "千瓦时"])
            if not (cycle_keyword or energy_keyword):
                continue
            for value, _, _ in extract_numbers(text):
                if not (0.05 <= value <= 8.0):
                    continue
                score = 0.60 + (line.confidence * 0.30)
                if cycle_keyword:
                    score += 0.10
                candidates.append(
                    make_candidate(
                        "kwh_per_cycle",
                        value,
                        line,
                        index,
                        score=score,
                        label_similarity=0.90,
                        method="washer_cycle_rule",
                    )
                )
        if context is not None:
            context["template_type"] = "washing_cycle"
            context["template_score"] = 0.8 if candidates else 0.0
        return candidates

    def pick_best(self, candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
        return pick_best_candidates(candidates, min_score=min_score)

    def route_algorithm(self, best: Dict[str, FieldCandidate], usage: UsageContext) -> ModuleDecision:
        per_cycle = best.get("kwh_per_cycle")
        if per_cycle is None:
            return ModuleDecision(
                algorithm_path="none",
                power_w=None,
                confidence=0.0,
                source=None,
                match_text=None,
                exact_energy_kwh=None,
                status="rejected",
                message="kwh per cycle not found in OCR text",
            )

        if usage.cycles is None or usage.cycles <= 0:
            return ModuleDecision(
                algorithm_path="washing_kwh_per_cycle",
                power_w=None,
                confidence=per_cycle.score,
                source="kwh_per_cycle",
                match_text=per_cycle.source_text,
                exact_energy_kwh=None,
                status="needs_confirmation",
                message="cycles required for washing machine estimate",
                needs_user_input=NeedsUserInput(field="cycles", message="请输入本月洗衣次数（cycles）"),
            )

        exact_energy = per_cycle.value * float(usage.cycles)
        power_w: Optional[float] = None
        if usage.hours_per_day > 0 and usage.days > 0:
            power_w = (exact_energy / (usage.hours_per_day * float(usage.days))) * 1000.0
        status = "auto_applied" if per_cycle.score >= 0.78 else "needs_confirmation"
        message = "ok" if status == "auto_applied" else "low confidence candidate requires confirmation"
        return ModuleDecision(
            algorithm_path="washing_kwh_per_cycle",
            power_w=power_w,
            confidence=per_cycle.score,
            source="kwh_per_cycle",
            match_text=per_cycle.source_text,
            exact_energy_kwh=exact_energy,
            status=status,
            message=message,
        )

