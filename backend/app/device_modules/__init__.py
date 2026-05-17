from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from ..ocr import TextLine
from .air_conditioner import AirConditionerModule
from .base import DeviceModule
from .generic_power import GenericPowerModule
from .refrigerator import RefrigeratorModule
from .washing_machine import WashingMachineModule
from .water_heater import WaterHeaterModule


PRIMARY_MODULES: Dict[str, DeviceModule] = {
    "AIR_CONDITIONER_INVERTER": AirConditionerModule(),
    "REFRIGERATOR": RefrigeratorModule(),
    "WASHING_MACHINE": WashingMachineModule(),
    "ELECTRIC_WATER_HEATER": WaterHeaterModule(),
}

GENERIC_DEVICE_TYPES = {"COOKING_HEATING", "HAIR_DRYER", "CUSTOM"}
SUPPORTED_DEVICE_TYPES = set(PRIMARY_MODULES.keys()) | GENERIC_DEVICE_TYPES


def get_device_module(device_type: str) -> DeviceModule:
    if device_type in PRIMARY_MODULES:
        return PRIMARY_MODULES[device_type]
    if device_type in GENERIC_DEVICE_TYPES:
        return GenericPowerModule(device_type)
    return GenericPowerModule("CUSTOM")


def detect_device_type(lines: List[TextLine]) -> Tuple[Optional[str], float, Dict[str, float]]:
    scores: Dict[str, float] = {}
    for dtype, module in PRIMARY_MODULES.items():
        scores[dtype] = round(module.detect_score(lines), 4)
    if not scores:
        return None, 0.0, scores
    detected_type = max(scores, key=lambda x: scores[x])
    detected_score = float(scores[detected_type])
    if detected_score < 0.35:
        return None, detected_score, scores
    return detected_type, detected_score, scores


def resolve_device_routing(
    selected_device_type: str,
    detected_device_type: Optional[str],
    detected_score: float,
) -> Tuple[str, Optional[str]]:
    if detected_device_type is None or detected_score < 0.68:
        return selected_device_type, None
    if selected_device_type == detected_device_type:
        return selected_device_type, None

    if selected_device_type == "CUSTOM":
        return detected_device_type, None

    warning = (
        f"selected device={selected_device_type} conflicts with OCR detected={detected_device_type}; "
        "algorithm switched to detected device type"
    )

    if selected_device_type in GENERIC_DEVICE_TYPES:
        return detected_device_type, warning
    if selected_device_type in PRIMARY_MODULES and detected_device_type in PRIMARY_MODULES:
        return detected_device_type, warning
    return selected_device_type, warning
