from __future__ import annotations

from typing import Dict, List, Optional

from ..ocr import TextLine
from .base import DeviceModule, FieldCandidate, ModuleDecision, UsageContext, pick_best_candidates
from .text_utils import extract_numbers, has_any_keyword, make_candidate, normalize_text


class WaterHeaterModule(DeviceModule):
    device_type = "ELECTRIC_WATER_HEATER"
    field_specs: Dict[str, Dict[str, object]] = {
        "rated_power_w": {"keywords": ["额定功率", "输入功率", "功率"], "range": (300.0, 8000.0)},
        "standby_loss_factor_24h": {"keywords": ["24小时固有能耗系数", "固有能耗系数"], "range": (0.1, 10.0)},
        "hot_water_output_rate": {"keywords": ["热水输出率"], "range": (1.0, 1000.0)},
    }
    template_detectors = ["热水器", "储水式", "额定功率", "固有能耗系数"]

    def detect_score(self, lines: List[TextLine]) -> float:
        score = 0.0
        for line in lines:
            text = line.text
            if has_any_keyword(text, ["热水器", "储水式"]):
                score += 0.18
            if has_any_keyword(text, ["额定功率", "固有能耗系数", "24小时"]):
                score += 0.22
        return min(1.0, score)

    def build_candidates(self, lines: List[TextLine], context: Optional[Dict[str, object]] = None) -> List[FieldCandidate]:
        candidates: List[FieldCandidate] = []
        for index, line in enumerate(lines):
            text = normalize_text(line.text)
            numbers = extract_numbers(text)
            if not numbers:
                continue
            for value, _, _ in numbers:
                if has_any_keyword(text, ["额定功率", "输入功率", "功率"]) and 300.0 <= value <= 8000.0:
                    score = 0.62 + (line.confidence * 0.30)
                    candidates.append(
                        make_candidate(
                            "rated_power_w",
                            value,
                            line,
                            index,
                            score=score,
                            label_similarity=0.9,
                            unit_score=1.0,
                            method="water_heater_power_rule",
                        )
                    )
                if has_any_keyword(text, ["固有能耗系数"]) and 0.1 <= value <= 10.0:
                    score = 0.52 + (line.confidence * 0.25)
                    candidates.append(
                        make_candidate(
                            "standby_loss_factor_24h",
                            value,
                            line,
                            index,
                            score=score,
                            label_similarity=0.8,
                            unit_score=0.6,
                            method="water_heater_info_rule",
                        )
                    )
                if has_any_keyword(text, ["热水输出率"]) and 1.0 <= value <= 1000.0:
                    score = 0.50 + (line.confidence * 0.25)
                    candidates.append(
                        make_candidate(
                            "hot_water_output_rate",
                            value,
                            line,
                            index,
                            score=score,
                            label_similarity=0.8,
                            unit_score=0.6,
                            method="water_heater_info_rule",
                        )
                    )
        if context is not None:
            context["template_type"] = "water_heater"
            context["template_score"] = 0.75 if candidates else 0.0
        return candidates

    def pick_best(self, candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
        return pick_best_candidates(candidates, min_score=min_score)

    def route_algorithm(self, best: Dict[str, FieldCandidate], usage: UsageContext) -> ModuleDecision:
        rated_power = best.get("rated_power_w")
        if rated_power is None:
            return ModuleDecision(
                algorithm_path="none",
                power_w=None,
                confidence=0.0,
                source=None,
                match_text=None,
                exact_energy_kwh=None,
                status="rejected",
                message="rated power not found in OCR text",
            )
        status = "auto_applied" if rated_power.score >= 0.78 else "needs_confirmation"
        message = "ok" if status == "auto_applied" else "low confidence candidate requires confirmation"
        return ModuleDecision(
            algorithm_path="water_heater_rated_power_band",
            power_w=rated_power.value,
            confidence=rated_power.score,
            source="rated_power_w",
            match_text=rated_power.source_text,
            exact_energy_kwh=None,
            status=status,
            message=message,
        )

