from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Protocol

from ..ocr import TextLine


@dataclass
class FieldCandidate:
    field: str
    value: float
    score: float
    label_similarity: float
    range_score: float
    unit_score: float
    layout_score: float
    ocr_conf_score: float
    source_text: str
    source_index: int
    template_score: float = 0.0
    method: str = "label_rule"


@dataclass
class UsageContext:
    hours_per_day: float
    days: int
    cycles: Optional[int] = None
    usage_mode: Optional[str] = None
    selected_device_type: Optional[str] = None
    effective_device_type: Optional[str] = None


@dataclass
class NeedsUserInput:
    field: str
    message: str


@dataclass
class ModuleDecision:
    algorithm_path: str
    power_w: Optional[float]
    confidence: float
    source: Optional[str]
    match_text: Optional[str]
    exact_energy_kwh: Optional[float]
    status: str  # auto_applied / needs_confirmation / rejected
    message: str
    needs_user_input: Optional[NeedsUserInput] = None


class DeviceModule(Protocol):
    device_type: str
    field_specs: Dict[str, Dict[str, object]]
    template_detectors: List[str]

    def detect_score(self, lines: List[TextLine]) -> float:
        ...

    def build_candidates(self, lines: List[TextLine], context: Optional[Dict[str, object]] = None) -> List[FieldCandidate]:
        ...

    def pick_best(self, candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
        ...

    def route_algorithm(self, best: Dict[str, FieldCandidate], usage: UsageContext) -> ModuleDecision:
        ...


def pick_best_candidates(candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
    best: Dict[str, FieldCandidate] = {}
    for candidate in candidates:
        if candidate.score < min_score:
            continue
        if candidate.field not in best or candidate.score > best[candidate.field].score:
            best[candidate.field] = candidate
    return best

