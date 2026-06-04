from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

from .field_candidates import FieldCandidate


@dataclass
class AlgorithmDecision:
    algorithm_path: str
    power_w: Optional[float]
    confidence: float
    source: Optional[str]
    match_text: Optional[str]
    exact_energy_kwh: Optional[float]
    status: str  # auto_applied / needs_confirmation / rejected
    message: str


def route_ac_algorithm(
    best: Dict[str, FieldCandidate],
    hours_per_day: float,
    days: int,
    auto_threshold: float = 0.78,
    confirm_threshold: float = 0.55,
) -> AlgorithmDecision:
    cooling = best.get("cooling_season_kwh")
    if cooling is not None:
        conf = cooling.score
        power_w = (cooling.value / 1136.0) * 1000.0
        exact_energy = (power_w / 1000.0) * hours_per_day * float(days)
        if conf >= auto_threshold:
            return AlgorithmDecision(
                algorithm_path="algorithm1",
                power_w=power_w,
                confidence=conf,
                source="season_kwh_1136",
                match_text=cooling.source_text,
                exact_energy_kwh=exact_energy,
                status="auto_applied",
                message="ok",
            )
        if conf >= confirm_threshold:
            return AlgorithmDecision(
                algorithm_path="algorithm1",
                power_w=power_w,
                confidence=conf,
                source="season_kwh_1136",
                match_text=cooling.source_text,
                exact_energy_kwh=exact_energy,
                status="needs_confirmation",
                message="low confidence candidate requires confirmation",
            )

    pmax = best.get("max_input_power_w")
    prated = best.get("rated_input_power_w")
    if pmax is not None and prated is not None:
        conf = min(pmax.score, prated.score)
        t1 = min(max(hours_per_day, 0.0), 1.0)
        t2 = max(hours_per_day - t1, 0.0)
        daily_kwh = (pmax.value / 1000.0) * t1 + ((prated.value * 0.35) / 1000.0) * t2
        exact_energy = daily_kwh * float(days)
        power_w = (exact_energy / (hours_per_day * float(days))) * 1000.0 if hours_per_day > 0 and days > 0 else prated.value
        if conf >= auto_threshold:
            return AlgorithmDecision(
                algorithm_path="algorithm2",
                power_w=power_w,
                confidence=conf,
                source="ac_curve_dynamic",
                match_text=f"{pmax.source_text}; {prated.source_text}",
                exact_energy_kwh=exact_energy,
                status="auto_applied",
                message="ok",
            )
        if conf >= confirm_threshold:
            return AlgorithmDecision(
                algorithm_path="algorithm2",
                power_w=power_w,
                confidence=conf,
                source="ac_curve_dynamic",
                match_text=f"{pmax.source_text}; {prated.source_text}",
                exact_energy_kwh=exact_energy,
                status="needs_confirmation",
                message="low confidence candidate requires confirmation",
            )

    input_power = best.get("input_power_w")
    if input_power is not None:
        conf = input_power.score
        t1 = min(max(hours_per_day, 0.0), 1.0)
        t2 = max(hours_per_day - t1, 0.0)
        daily_kwh = (input_power.value / 1000.0) * t1 + ((input_power.value * 0.35) / 1000.0) * t2
        exact_energy = daily_kwh * float(days)
        power_w = (exact_energy / (hours_per_day * float(days))) * 1000.0 if hours_per_day > 0 and days > 0 else input_power.value
        if conf >= auto_threshold:
            return AlgorithmDecision(
                algorithm_path="algorithm2",
                power_w=power_w,
                confidence=conf,
                source="ac_fixed_dynamic",
                match_text=input_power.source_text,
                exact_energy_kwh=exact_energy,
                status="auto_applied",
                message="ok",
            )
        if conf >= confirm_threshold:
            return AlgorithmDecision(
                algorithm_path="algorithm2",
                power_w=power_w,
                confidence=conf,
                source="ac_fixed_dynamic",
                match_text=input_power.source_text,
                exact_energy_kwh=exact_energy,
                status="needs_confirmation",
                message="low confidence candidate requires confirmation",
            )

    return AlgorithmDecision(
        algorithm_path="none",
        power_w=None,
        confidence=0.0,
        source=None,
        match_text=None,
        exact_energy_kwh=None,
        status="rejected",
        message="power not found in OCR text",
    )
