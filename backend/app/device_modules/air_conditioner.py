from __future__ import annotations

from typing import Dict, List, Optional

from ..ac_algorithm import route_ac_algorithm
from ..field_candidates import FieldCandidate as LegacyFieldCandidate
from ..field_candidates import build_field_candidates as legacy_build_field_candidates
from ..ocr import TextLine
from .base import DeviceModule, FieldCandidate, ModuleDecision, UsageContext, pick_best_candidates
from .text_utils import has_any_keyword


class AirConditionerModule(DeviceModule):
    device_type = "AIR_CONDITIONER_INVERTER"
    field_specs: Dict[str, Dict[str, object]] = {}
    template_detectors = ["gb12021.3", "gb21455", "kfr", "apf", "eer", "kwh"]

    def detect_score(self, lines: List[TextLine]) -> float:
        score = 0.0
        for line in lines:
            text = line.text
            if has_any_keyword(text, ["gb12021.3", "gb21455"]):
                score += 0.45
            if has_any_keyword(text, ["kfr", "apf", "eer"]):
                score += 0.20
            if has_any_keyword(text, ["kwh", "输入功率", "制冷量", "制冷季节耗电量"]):
                score += 0.08
        return min(1.0, score)

    def build_candidates(self, lines: List[TextLine], context: Optional[Dict[str, object]] = None) -> List[FieldCandidate]:
        local_context: Dict[str, object] = {}
        legacy_candidates = legacy_build_field_candidates(lines, context=local_context)
        candidates = [
            FieldCandidate(
                field=c.field,
                value=c.value,
                score=c.score,
                label_similarity=c.label_similarity,
                range_score=c.range_score,
                unit_score=c.unit_score,
                layout_score=c.layout_score,
                ocr_conf_score=c.ocr_conf_score,
                source_text=c.source_text,
                source_index=c.source_index,
                template_score=c.template_score,
                method=c.method,
            )
            for c in legacy_candidates
        ]
        if context is not None:
            context.update(local_context)
        return candidates

    def pick_best(self, candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
        return pick_best_candidates(candidates, min_score=min_score)

    def route_algorithm(self, best: Dict[str, FieldCandidate], usage: UsageContext) -> ModuleDecision:
        legacy_best = {
            field: LegacyFieldCandidate(
                field=c.field,
                value=c.value,
                score=c.score,
                label_similarity=c.label_similarity,
                range_score=c.range_score,
                unit_score=c.unit_score,
                layout_score=c.layout_score,
                ocr_conf_score=c.ocr_conf_score,
                source_text=c.source_text,
                source_index=c.source_index,
                template_score=c.template_score,
                method=c.method,
            )
            for field, c in best.items()
        }
        decision = route_ac_algorithm(
            legacy_best,
            hours_per_day=usage.hours_per_day,
            days=usage.days,
        )
        return ModuleDecision(
            algorithm_path=decision.algorithm_path,
            power_w=decision.power_w,
            confidence=decision.confidence,
            source=decision.source,
            match_text=decision.match_text,
            exact_energy_kwh=decision.exact_energy_kwh,
            status=decision.status,
            message=decision.message,
            needs_user_input=None,
        )
