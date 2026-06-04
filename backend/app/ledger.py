from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from .billing import estimate_simple_bill
from .ocr import CONF_THRESHOLD

MAX_LEDGER_ITEMS = 5

ERROR_LEDGER_LIMIT_EXCEEDED = "LEDGER_LIMIT_EXCEEDED"
ERROR_LEDGER_ITEM_NOT_FOUND = "LEDGER_ITEM_NOT_FOUND"
ERROR_LEDGER_SOURCE_NOT_FOUND = "LEDGER_SOURCE_NOT_FOUND"
ERROR_LEDGER_INVALID_INPUT = "LEDGER_INVALID_INPUT"
ERROR_LEDGER_EMPTY_RESULT = "LEDGER_EMPTY_RESULT"


class BillModel(BaseModel):
    min_yuan: float
    default_yuan: float
    max_yuan: float


class EnergyModel(BaseModel):
    min_kwh: float
    default_kwh: float
    max_kwh: float


class DeviceLedgerItem(BaseModel):
    id: str
    name: str
    device_type: str
    detected_device_type: Optional[str] = None
    custom_device_name: Optional[str] = None
    source: Literal["ocr", "manual"]
    monthly_kwh: Optional[float] = None
    monthly_yuan: Optional[float] = None
    bill: Optional[BillModel] = None
    energy: Optional[EnergyModel] = None
    power_w: Optional[float] = None
    confidence: Optional[float] = None
    algorithm_path: Optional[str] = None
    risk_level: Literal["low", "medium", "high", "unknown"]
    risk_reason: Optional[str] = None
    device_mismatch_warning: Optional[str] = None
    diagnosis_mode: Optional[str] = None
    user_visible_status: Optional[str] = None
    review_reasons: List[str] = Field(default_factory=list)
    recommended_next_input: List[str] = Field(default_factory=list)
    user_visible_warnings: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
    raw_estimate_request_id: Optional[str] = None


class LedgerSummary(BaseModel):
    device_count: int
    max_devices: int
    total_monthly_kwh: float
    total_monthly_yuan: float
    highest_cost_device_id: Optional[str] = None
    highest_cost_ratio: float = 0.0
    has_low_confidence_items: bool = False


class LedgerState(BaseModel):
    success: bool = True
    devices: List[DeviceLedgerItem]
    summary: LedgerSummary


class LedgerError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class LedgerService:
    def __init__(self, max_items: int = MAX_LEDGER_ITEMS) -> None:
        self.max_items = max_items
        self._items: Dict[str, Dict[str, object]] = {}

    def clear(self) -> None:
        self._items.clear()

    def list_state(self) -> LedgerState:
        items = [self._to_response_item(x) for x in self._items.values()]
        return LedgerState(devices=items, summary=self._build_summary(items))

    def add_from_result_store(self, result_store: Dict[str, Dict[str, object]], request_id: str, name: Optional[str]) -> DeviceLedgerItem:
        self._ensure_capacity()
        payload = result_store.get(request_id)
        if not payload:
            raise LedgerError(ERROR_LEDGER_SOURCE_NOT_FOUND, "request_id not found in result store")
        if not payload.get("success"):
            raise LedgerError(ERROR_LEDGER_EMPTY_RESULT, "estimate source is not successful")
        device_type = str(payload.get("device_type") or "").strip()
        if not device_type:
            raise LedgerError(ERROR_LEDGER_EMPTY_RESULT, "device_type missing in estimate source")
        raw_name = str(name or "").strip()
        item_name = raw_name or str(payload.get("custom_device_name") or "").strip() or device_type
        bill = payload.get("bill") if isinstance(payload.get("bill"), dict) else None
        energy = payload.get("energy") if isinstance(payload.get("energy"), dict) else None
        save_allowed = payload.get("save_allowed")
        if isinstance(save_allowed, bool) and not save_allowed:
            raise LedgerError(ERROR_LEDGER_EMPTY_RESULT, "estimate source is not allowed to save")
        if bill is None or energy is None:
            raise LedgerError(ERROR_LEDGER_EMPTY_RESULT, "estimate source missing bill/energy")
        raw: Dict[str, object] = {
            "id": f"ldg-{uuid.uuid4().hex[:10]}",
            "name": item_name,
            "device_type": device_type,
            "detected_device_type": payload.get("detected_device_type"),
            "custom_device_name": payload.get("custom_device_name"),
            "source": "ocr",
            "monthly_kwh": _safe_value_from_range(energy, "default_kwh"),
            "monthly_yuan": _safe_value_from_range(bill, "default_yuan"),
            "bill": bill,
            "energy": energy,
            "power_w": payload.get("power_w"),
            "confidence": payload.get("confidence"),
            "algorithm_path": payload.get("algorithm_path"),
            "device_mismatch_warning": payload.get("device_mismatch_warning"),
            "diagnosis_mode": payload.get("diagnosis_mode"),
            "user_visible_status": payload.get("user_visible_status"),
            "review_reasons": _to_str_list(payload.get("review_reasons")),
            "recommended_next_input": _to_str_list(payload.get("recommended_next_input")),
            "user_visible_warnings": _to_str_list(payload.get("user_visible_warnings")),
            "raw_estimate_request_id": request_id,
            "_hours_per_day": _to_opt_float(payload.get("observability", {}).get("hours_per_day")) if isinstance(payload.get("observability"), dict) else None,
            "_days": _to_opt_int(payload.get("observability", {}).get("days")) if isinstance(payload.get("observability"), dict) else None,
            "_landlord_rate_yuan_per_kwh": _to_opt_float(payload.get("observability", {}).get("landlord_rate_yuan_per_kwh")) if isinstance(payload.get("observability"), dict) else None,
            "_cycles": _to_opt_int(payload.get("observability", {}).get("cycles")) if isinstance(payload.get("observability"), dict) else None,
        }
        raw["risk_level"], raw["risk_reason"] = self._compute_risk(raw, [])
        now = _utc_now()
        raw["created_at"] = now
        raw["updated_at"] = now
        self._items[str(raw["id"])] = raw
        return self._to_response_item(raw)

    def add_manual(
        self,
        *,
        name: str,
        device_type: str,
        monthly_kwh: Optional[float],
        monthly_yuan: Optional[float],
        power_w: Optional[float],
        hours_per_day: Optional[float],
        days: Optional[int],
        landlord_rate_yuan_per_kwh: Optional[float],
        cycles: Optional[int],
    ) -> DeviceLedgerItem:
        self._ensure_capacity()
        clean_name = name.strip()
        clean_type = device_type.strip()
        if not clean_name or not clean_type:
            raise LedgerError(ERROR_LEDGER_INVALID_INPUT, "manual mode requires non-empty name and device_type")
        bill = None
        energy = None
        if monthly_yuan is None and power_w is not None and hours_per_day is not None and days is not None and landlord_rate_yuan_per_kwh is not None:
            calc = estimate_simple_bill(
                power_w=power_w,
                hours_per_day=hours_per_day,
                days=days,
                landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
                device_type=clean_type,
            )
            energy = calc["energy"]
            bill = calc["bill"]
            monthly_yuan = float(bill["default_yuan"])
            monthly_kwh = float(energy["default_kwh"])
        raw: Dict[str, object] = {
            "id": f"ldg-{uuid.uuid4().hex[:10]}",
            "name": clean_name,
            "device_type": clean_type,
            "detected_device_type": None,
            "custom_device_name": None,
            "source": "manual",
            "monthly_kwh": monthly_kwh,
            "monthly_yuan": monthly_yuan,
            "bill": bill,
            "energy": energy,
            "power_w": power_w,
            "confidence": None,
            "algorithm_path": "manual_input",
            "device_mismatch_warning": None,
            "diagnosis_mode": "confident",
            "user_visible_status": "手动录入结果可用于估算",
            "review_reasons": [],
            "recommended_next_input": [],
            "user_visible_warnings": ["当前结果基于手动输入字段。"],
            "raw_estimate_request_id": None,
            "_hours_per_day": hours_per_day,
            "_days": days,
            "_landlord_rate_yuan_per_kwh": landlord_rate_yuan_per_kwh,
            "_cycles": cycles,
        }
        raw["risk_level"], raw["risk_reason"] = self._compute_risk(raw, [])
        now = _utc_now()
        raw["created_at"] = now
        raw["updated_at"] = now
        self._items[str(raw["id"])] = raw
        return self._to_response_item(raw)

    def patch_item(
        self,
        item_id: str,
        *,
        name: Optional[str],
        hours_per_day: Optional[float],
        days: Optional[int],
        landlord_rate_yuan_per_kwh: Optional[float],
        cycles: Optional[int],
    ) -> DeviceLedgerItem:
        raw = self._items.get(item_id)
        if not raw:
            raise LedgerError(ERROR_LEDGER_ITEM_NOT_FOUND, "ledger item not found")
        if name is not None:
            clean_name = name.strip()
            if not clean_name:
                raise LedgerError(ERROR_LEDGER_INVALID_INPUT, "name cannot be empty")
            raw["name"] = clean_name
        if hours_per_day is not None:
            raw["_hours_per_day"] = hours_per_day
        if days is not None:
            raw["_days"] = days
        if landlord_rate_yuan_per_kwh is not None:
            raw["_landlord_rate_yuan_per_kwh"] = landlord_rate_yuan_per_kwh
        if cycles is not None:
            raw["_cycles"] = cycles
        self._recompute_if_possible(raw)
        raw["updated_at"] = _utc_now()
        raw["risk_level"], raw["risk_reason"] = self._compute_risk(raw, [])
        return self._to_response_item(raw)

    def delete_item(self, item_id: str) -> None:
        if item_id not in self._items:
            raise LedgerError(ERROR_LEDGER_ITEM_NOT_FOUND, "ledger item not found")
        self._items.pop(item_id, None)

    def _recompute_if_possible(self, raw: Dict[str, object]) -> None:
        power_w = _to_opt_float(raw.get("power_w"))
        hours_per_day = _to_opt_float(raw.get("_hours_per_day"))
        days = _to_opt_int(raw.get("_days"))
        rate = _to_opt_float(raw.get("_landlord_rate_yuan_per_kwh"))
        if power_w is None or hours_per_day is None or days is None or rate is None:
            return
        calc = estimate_simple_bill(
            power_w=power_w,
            hours_per_day=hours_per_day,
            days=days,
            landlord_rate_yuan_per_kwh=rate,
            device_type=str(raw.get("device_type") or "CUSTOM"),
        )
        raw["energy"] = calc["energy"]
        raw["bill"] = calc["bill"]
        raw["monthly_kwh"] = float(calc["energy"]["default_kwh"])
        raw["monthly_yuan"] = float(calc["bill"]["default_yuan"])
        if str(raw.get("source")) == "manual":
            raw["algorithm_path"] = "manual_recomputed"

    def _compute_risk(self, raw: Dict[str, object], peers: List[Dict[str, object]]) -> tuple[str, Optional[str]]:
        monthly = _to_opt_float(raw.get("monthly_yuan"))
        confidence = _to_opt_float(raw.get("confidence"))
        if monthly is None or (confidence is not None and confidence < CONF_THRESHOLD):
            return "unknown", "missing monthly_yuan or low confidence"
        total = monthly + sum(_to_opt_float(x.get("monthly_yuan")) or 0.0 for x in peers)
        ratio = monthly / total if total > 0 else 0.0
        if ratio >= 0.5 or monthly >= 150:
            return "high", ">=50% of total or >=150 yuan"
        if monthly >= 50:
            return "medium", ">=50 yuan"
        return "low", "<50 yuan"

    def _build_summary(self, items: List[DeviceLedgerItem]) -> LedgerSummary:
        total_monthly_yuan = round(sum(x.monthly_yuan or 0.0 for x in items), 2)
        total_monthly_kwh = round(sum(x.monthly_kwh or 0.0 for x in items), 2)
        highest = max(items, key=lambda x: x.monthly_yuan or -1.0, default=None)
        highest_cost = highest.monthly_yuan if highest and highest.monthly_yuan is not None else 0.0
        ratio = (highest_cost / total_monthly_yuan) if total_monthly_yuan > 0 else 0.0
        has_low_confidence = any((x.confidence is not None and x.confidence < CONF_THRESHOLD) for x in items)
        return LedgerSummary(
            device_count=len(items),
            max_devices=self.max_items,
            total_monthly_kwh=total_monthly_kwh,
            total_monthly_yuan=total_monthly_yuan,
            highest_cost_device_id=highest.id if highest and highest_cost > 0 else None,
            highest_cost_ratio=round(ratio, 4),
            has_low_confidence_items=has_low_confidence,
        )

    def _ensure_capacity(self) -> None:
        if len(self._items) >= self.max_items:
            raise LedgerError(ERROR_LEDGER_LIMIT_EXCEEDED, f"ledger supports at most {self.max_items} devices")

    def _to_response_item(self, raw: Dict[str, object]) -> DeviceLedgerItem:
        return DeviceLedgerItem(
            id=str(raw["id"]),
            name=str(raw["name"]),
            device_type=str(raw["device_type"]),
            detected_device_type=_to_opt_str(raw.get("detected_device_type")),
            custom_device_name=_to_opt_str(raw.get("custom_device_name")),
            source=str(raw["source"]),  # type: ignore[arg-type]
            monthly_kwh=_to_opt_float(raw.get("monthly_kwh")),
            monthly_yuan=_to_opt_float(raw.get("monthly_yuan")),
            bill=BillModel(**raw["bill"]) if isinstance(raw.get("bill"), dict) else None,
            energy=EnergyModel(**raw["energy"]) if isinstance(raw.get("energy"), dict) else None,
            power_w=_to_opt_float(raw.get("power_w")),
            confidence=_to_opt_float(raw.get("confidence")),
            algorithm_path=_to_opt_str(raw.get("algorithm_path")),
            risk_level=str(raw.get("risk_level") or "unknown"),  # type: ignore[arg-type]
            risk_reason=_to_opt_str(raw.get("risk_reason")),
            device_mismatch_warning=_to_opt_str(raw.get("device_mismatch_warning")),
            diagnosis_mode=_to_opt_str(raw.get("diagnosis_mode")),
            user_visible_status=_to_opt_str(raw.get("user_visible_status")),
            review_reasons=_to_str_list(raw.get("review_reasons")),
            recommended_next_input=_to_str_list(raw.get("recommended_next_input")),
            user_visible_warnings=_to_str_list(raw.get("user_visible_warnings")),
            created_at=str(raw["created_at"]),
            updated_at=str(raw["updated_at"]),
            raw_estimate_request_id=_to_opt_str(raw.get("raw_estimate_request_id")),
        )


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_opt_float(value: object) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_opt_int(value: object) -> Optional[int]:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_opt_str(value: object) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _to_str_list(value: object) -> List[str]:
    if not isinstance(value, list):
        return []
    output: List[str] = []
    for item in value:
        text = _to_opt_str(item)
        if text is not None:
            output.append(text)
    return output


def _safe_value_from_range(payload: Optional[Dict[str, object]], key: str) -> Optional[float]:
    if not payload:
        return None
    return _to_opt_float(payload.get(key))
