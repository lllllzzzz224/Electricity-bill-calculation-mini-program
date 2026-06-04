from __future__ import annotations

import re
from typing import Dict, List, Optional

from ..ocr import TextLine
from .base import DeviceModule, FieldCandidate, ModuleDecision, UsageContext, pick_best_candidates
from .text_utils import extract_numbers, has_any_keyword, make_candidate, normalize_text


LOAD_FACTOR_BY_DEVICE = {
    "HAIR_DRYER": 0.95,
    "COOKING_HEATING": 0.85,
    "CUSTOM": 0.70,
}


class GenericPowerModule(DeviceModule):
    field_specs: Dict[str, Dict[str, object]] = {"input_power_w": {"range": (80.0, 12000.0)}}
    template_detectors: List[str] = ["功率", "kw", "w", "v", "a"]

    def __init__(self, device_type: str) -> None:
        self.device_type = device_type

    def detect_score(self, lines: List[TextLine]) -> float:
        score = 0.0
        for line in lines:
            if has_any_keyword(line.text, ["功率", "kw", "w", "v", "a"]):
                score += 0.12
        return min(0.55, score)

    def _extract_power_candidates(self, line: TextLine, index: int) -> List[FieldCandidate]:
        text = normalize_text(line.text)
        output: List[FieldCandidate] = []

        for kw_value in re.findall(r"(\d+(?:\.\d+)?)\s*kw\b", text):
            try:
                value = float(kw_value) * 1000.0
            except ValueError:
                continue
            if 80.0 <= value <= 12000.0:
                output.append(
                    make_candidate(
                        "input_power_w",
                        value,
                        line,
                        index,
                        score=0.66 + line.confidence * 0.28,
                        label_similarity=0.85,
                        unit_score=1.0,
                        method="generic_kw_rule",
                    )
                )

        for w_value in re.findall(r"(\d+(?:\.\d+)?)\s*w\b", text):
            try:
                value = float(w_value)
            except ValueError:
                continue
            if 80.0 <= value <= 12000.0:
                output.append(
                    make_candidate(
                        "input_power_w",
                        value,
                        line,
                        index,
                        score=0.64 + line.confidence * 0.28,
                        label_similarity=0.82,
                        unit_score=1.0,
                        method="generic_w_rule",
                    )
                )

        va_match = re.search(r"(\d+(?:\.\d+)?)\s*v[^0-9a-z]+(\d+(?:\.\d+)?)\s*a", text)
        if va_match:
            try:
                volts = float(va_match.group(1))
                amps = float(va_match.group(2))
                value = volts * amps
            except ValueError:
                value = 0.0
            if 80.0 <= value <= 12000.0:
                output.append(
                    make_candidate(
                        "input_power_w",
                        value,
                        line,
                        index,
                        score=0.62 + line.confidence * 0.28,
                        label_similarity=0.8,
                        unit_score=0.9,
                        method="generic_va_rule",
                    )
                )

        if not output and has_any_keyword(text, ["功率"]):
            for value, _, _ in extract_numbers(text):
                if 80.0 <= value <= 12000.0:
                    output.append(
                        make_candidate(
                            "input_power_w",
                            value,
                            line,
                            index,
                            score=0.60 + line.confidence * 0.25,
                            label_similarity=0.75,
                            unit_score=0.7,
                            method="generic_power_keyword_rule",
                        )
                    )
        return output

    def build_candidates(self, lines: List[TextLine], context: Optional[Dict[str, object]] = None) -> List[FieldCandidate]:
        candidates: List[FieldCandidate] = []
        for index, line in enumerate(lines):
            candidates.extend(self._extract_power_candidates(line, index))
        if context is not None:
            context["template_type"] = "generic_power"
            context["template_score"] = 0.65 if candidates else 0.0
        return candidates

    def pick_best(self, candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
        return pick_best_candidates(candidates, min_score=min_score)

    def route_algorithm(self, best: Dict[str, FieldCandidate], usage: UsageContext) -> ModuleDecision:
        power = best.get("input_power_w")
        if power is None:
            return ModuleDecision(
                algorithm_path="none",
                power_w=None,
                confidence=0.0,
                source=None,
                match_text=None,
                exact_energy_kwh=None,
                status="rejected",
                message="power not found in OCR text",
            )

        hours = usage.hours_per_day
        if usage.usage_mode == "always_on":
            hours = 24.0
        days = max(usage.days, 1)
        load_factor = LOAD_FACTOR_BY_DEVICE.get(usage.effective_device_type or self.device_type, 0.7)
        exact_energy = (power.value / 1000.0) * hours * float(days) * load_factor
        status = "auto_applied" if power.score >= 0.78 else "needs_confirmation"
        message = "ok" if status == "auto_applied" else "low confidence candidate requires confirmation"
        return ModuleDecision(
            algorithm_path=f"generic_power_{self.device_type.lower()}",
            power_w=power.value,
            confidence=power.score,
            source="input_power_w",
            match_text=power.source_text,
            exact_energy_kwh=exact_energy,
            status=status,
            message=message,
        )

