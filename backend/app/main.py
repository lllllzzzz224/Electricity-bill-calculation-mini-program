from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
import uuid
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Dict, List, Literal, Optional, Tuple

import cv2
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import AgentAskRequest, AgentAskResponse, AgentAskService, AgentInsightsOutput, AgentInsightsRequest, AgentService
from .billing import estimate_simple_bill, validate_manual_power_range
from .device_modules import SUPPORTED_DEVICE_TYPES, detect_device_type, get_device_module, resolve_device_routing
from .device_modules.base import FieldCandidate, NeedsUserInput, UsageContext
from .ledger import (
    ERROR_LEDGER_EMPTY_RESULT,
    ERROR_LEDGER_INVALID_INPUT,
    ERROR_LEDGER_ITEM_NOT_FOUND,
    ERROR_LEDGER_LIMIT_EXCEEDED,
    ERROR_LEDGER_SOURCE_NOT_FOUND,
    DeviceLedgerItem,
    LedgerError,
    LedgerService,
    LedgerSummary,
)
from .ocr import CONF_THRESHOLD, run_ocr
from .ocr_runtime_diag import collect_runtime_diagnostics
from .preprocess import RoiBox, choose_ocr_branch, decode_image_bytes, preprocess_image, preprocess_small_label_image
from .rag import QaAskRequest, QaAskResponse, QaService, RagAdviceRequest, RagAdviceResponse, RagAdviceService

app = FastAPI(title="Electricity Bill Prototype API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STATIC_DIR = os.path.join(ROOT_DIR, "static")
app.mount("/prototype", StaticFiles(directory=STATIC_DIR), name="prototype")


class BillModel(BaseModel):
    min_yuan: float
    default_yuan: float
    max_yuan: float


class EnergyModel(BaseModel):
    min_kwh: float
    default_kwh: float
    max_kwh: float


class NeedsUserInputModel(BaseModel):
    field: str
    message: str


class EstimateResponse(BaseModel):
    success: bool
    request_id: str
    device_type: Optional[str] = None
    detected_device_type: Optional[str] = None
    power_w: Optional[float] = None
    source: Optional[str] = None
    confidence: Optional[float] = None
    match_text: Optional[str] = None
    energy: Optional[EnergyModel] = None
    bill: Optional[BillModel] = None
    algorithm_path: Optional[str] = None
    field_candidates: Optional[List[Dict[str, object]]] = None
    observability: Optional[Dict[str, object]] = None
    needs_user_input: Optional[NeedsUserInputModel] = None
    device_mismatch_warning: Optional[str] = None
    diagnosis_mode: Optional[str] = None
    user_visible_status: Optional[str] = None
    review_reasons: Optional[List[str]] = None
    recommended_next_input: Optional[List[str]] = None
    user_visible_warnings: Optional[List[str]] = None
    result_state: Optional[str] = None
    save_allowed: bool = False
    user_status_title: Optional[str] = None
    user_status_message: Optional[str] = None
    next_input_codes: Optional[List[str]] = None
    next_input_labels: Optional[List[str]] = None
    debug_trace: Optional[Dict[str, object]] = None
    error_code: Optional[str] = None
    fallback_required: bool = False
    message: Optional[str] = None


class BillingSimpleRequest(BaseModel):
    power_w: float = Field(..., ge=100, le=5000)
    hours_per_day: float = Field(..., gt=0, le=24)
    days: int = Field(..., ge=1, le=31)
    landlord_rate_yuan_per_kwh: float = Field(..., gt=0, le=10)
    device_type: str = "CUSTOM"
    custom_device_name: Optional[str] = None


class LedgerAddEstimatePayload(BaseModel):
    request_id: str
    name: Optional[str] = None


class LedgerAddManualPayload(BaseModel):
    name: str
    device_type: str
    monthly_kwh: Optional[float] = None
    monthly_yuan: Optional[float] = None
    power_w: Optional[float] = None
    hours_per_day: Optional[float] = None
    days: Optional[int] = None
    landlord_rate_yuan_per_kwh: Optional[float] = None
    cycles: Optional[int] = None


class LedgerCreateRequest(BaseModel):
    estimate_result: Optional[LedgerAddEstimatePayload] = None
    manual: Optional[LedgerAddManualPayload] = None


class LedgerPatchRequest(BaseModel):
    name: Optional[str] = None
    hours_per_day: Optional[float] = None
    days: Optional[int] = None
    landlord_rate_yuan_per_kwh: Optional[float] = None
    cycles: Optional[int] = None


class LedgerListResponse(BaseModel):
    success: bool
    devices: List[DeviceLedgerItem]
    summary: LedgerSummary


class LedgerItemResponse(BaseModel):
    success: bool
    item: DeviceLedgerItem


RESULT_STORE: Dict[str, Dict[str, object]] = {}
LEDGER_SERVICE = LedgerService()
OCR_SEMAPHORE = asyncio.Semaphore(int(os.getenv("OCR_MAX_CONCURRENCY", "1")))
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(6 * 1024 * 1024)))
MAX_RESULT_STORE = int(os.getenv("MAX_RESULT_STORE", "300"))
DEBUG_CACHE_ROOT = Path(ROOT_DIR) / "_cache" / "debug"
MAX_DEBUG_TRACE_DIRS = int(os.getenv("MAX_DEBUG_TRACE_DIRS", "40"))
ALLOWED_USAGE_MODES = {"hours", "cycles", "always_on"}
DEEP_HEALTH_TIMEOUT_SECONDS = int(os.getenv("DEEP_HEALTH_TIMEOUT_SECONDS", "60"))

ERROR_INVALID_IMAGE = "INVALID_IMAGE"
ERROR_IMAGE_TOO_LARGE = "IMAGE_TOO_LARGE"
ERROR_INVALID_DEVICE_TYPE = "INVALID_DEVICE_TYPE"
ERROR_INVALID_USAGE_INPUT = "INVALID_USAGE_INPUT"
ERROR_OCR_RUNTIME = "OCR_RUNTIME_ERROR"
ERROR_POWER_NOT_FOUND = "POWER_NOT_FOUND"
ERROR_NEEDS_USER_INPUT = "NEEDS_USER_INPUT"
ERROR_DEVICE_MISMATCH = "DEVICE_MISMATCH"
ERROR_IMAGE_DECODE_FAILED = "IMAGE_DECODE_FAILED"
ALLOWED_CAPTURE_MIME = {"image/jpeg", "image/png", "image/webp"}
DIAGNOSIS_MODES = {"confident", "needs_review", "needs_user_input", "fallback"}
NEXT_INPUT_ACTIONS = {
    "retake_photo",
    "manual_power",
    "manual_cycles",
    "confirm_device_type",
    "confirm_usage_hours",
}
NEXT_INPUT_LABELS: Dict[str, str] = {
    "retake_photo": "建议补拍一张更清晰的铭牌照片",
    "manual_power": "请手动补充设备功率（W）",
    "manual_cycles": "请补充本月使用次数",
    "confirm_device_type": "请确认设备类型后重试",
    "confirm_usage_hours": "请确认每天使用时长和计费天数",
}
RESULT_STATE_USABLE = "usable"
RESULT_STATE_USABLE_WITH_REVIEW = "usable_with_review"
RESULT_STATE_NEEDS_USER_INPUT = "needs_user_input"
RESULT_STATE_FALLBACK_REQUIRED = "fallback_required"
RESULT_STATE_FAILED = "failed"
LEDGER_ERROR_STATUS = {
    ERROR_LEDGER_LIMIT_EXCEEDED: 409,
    ERROR_LEDGER_ITEM_NOT_FOUND: 404,
    ERROR_LEDGER_SOURCE_NOT_FOUND: 404,
    ERROR_LEDGER_INVALID_INPUT: 422,
    ERROR_LEDGER_EMPTY_RESULT: 422,
}


def _raise_ledger_error(exc: LedgerError) -> None:
    raise HTTPException(
        status_code=LEDGER_ERROR_STATUS.get(exc.code, 400),
        detail={"success": False, "error_code": exc.code, "message": exc.message},
    )


def _agent_service() -> AgentService:
    return AgentService()


def _rag_service() -> RagAdviceService:
    return RagAdviceService()


def _qa_service() -> QaService:
    return QaService()


def _agent_ask_service() -> AgentAskService:
    return AgentAskService()


def _append_unique(items: List[str], value: Optional[str]) -> None:
    if value is None:
        return
    cleaned = str(value).strip()
    if cleaned and cleaned not in items:
        items.append(cleaned)


def _build_status_contract(
    *,
    success: bool,
    fallback_required: bool,
    diagnosis_mode: Optional[str],
    needs_user_input: Optional[NeedsUserInput],
    recommended_next_input: List[str],
    user_visible_status: Optional[str],
    user_visible_warnings: List[str],
    message: Optional[str],
    has_estimate_values: bool,
) -> Dict[str, object]:
    codes = [x for x in recommended_next_input if x in NEXT_INPUT_ACTIONS]
    labels = [NEXT_INPUT_LABELS.get(code, code) for code in codes]
    mode = diagnosis_mode or "confident"

    if not success:
        if mode == "needs_user_input" or needs_user_input is not None:
            result_state = RESULT_STATE_NEEDS_USER_INPUT
            title = "缺少关键信息"
            msg = (needs_user_input.message if needs_user_input is not None else None) or user_visible_status or message
        elif fallback_required:
            result_state = RESULT_STATE_FALLBACK_REQUIRED
            title = "识别未完成"
            msg = user_visible_status or message or "这次铭牌识别不够稳定，建议重新拍摄后再试。"
        else:
            result_state = RESULT_STATE_FAILED
            title = "暂时无法识别"
            msg = user_visible_status or message or "本次识别失败，请稍后重试。"
    else:
        if has_estimate_values:
            if mode == "confident" and not fallback_required and needs_user_input is None:
                result_state = RESULT_STATE_USABLE
                title = "结果可用"
                msg = user_visible_status or "识别结果可用于初步估算。"
            else:
                result_state = RESULT_STATE_USABLE_WITH_REVIEW
                title = "结果可用，建议核对"
                msg = user_visible_status or "已估算出电费，但建议核对铭牌关键参数后再确认。"
        elif mode == "needs_user_input" or needs_user_input is not None:
            result_state = RESULT_STATE_NEEDS_USER_INPUT
            title = "缺少关键信息"
            msg = (needs_user_input.message if needs_user_input is not None else None) or user_visible_status or "请先补充关键字段后再估算。"
        else:
            result_state = RESULT_STATE_FALLBACK_REQUIRED if fallback_required else RESULT_STATE_FAILED
            title = "识别未完成"
            msg = user_visible_status or "暂时无法估算电费，请补充关键参数或重新拍摄铭牌。"

    if not msg:
        if user_visible_warnings:
            msg = user_visible_warnings[0]
        else:
            msg = "请根据提示补充信息后继续。"

    save_allowed = bool(success and has_estimate_values and result_state in {RESULT_STATE_USABLE, RESULT_STATE_USABLE_WITH_REVIEW})
    return {
        "result_state": result_state,
        "save_allowed": save_allowed,
        "user_status_title": title,
        "user_status_message": msg,
        "next_input_codes": codes,
        "next_input_labels": labels,
    }


def _derive_diagnosis_support(
    *,
    success: bool,
    error_code: Optional[str],
    message: Optional[str],
    confidence: Optional[float],
    needs_user_input: Optional[NeedsUserInput],
    device_mismatch_warning: Optional[str],
    observability: Optional[Dict[str, object]],
    fallback_required: bool,
    decision_status: Optional[str],
) -> Dict[str, object]:
    mode: Literal["confident", "needs_review", "needs_user_input", "fallback"] = "confident"
    status_text = "识别结果可用于初步估算"
    review_reasons: List[str] = []
    recommended_next_input: List[str] = []
    user_visible_warnings: List[str] = []
    normalized_message = (message or "").lower()
    obs = observability or {}
    input_binding_risk_flags = obs.get("input_binding_risk_flags")
    season_missing_reasons = obs.get("season_missing_reasons")

    def mark_needs_review() -> None:
        nonlocal mode, status_text
        if mode == "confident":
            mode = "needs_review"
        if mode == "needs_review":
            status_text = "这次铭牌识别不够稳定，建议复核"

    if needs_user_input is not None:
        mode = "needs_user_input"
        status_text = "缺少关键字段，请手动补充后再估算"
        field = (needs_user_input.field or "").strip().lower()
        if field == "cycles":
            _append_unique(review_reasons, "缺少使用次数")
            _append_unique(recommended_next_input, "manual_cycles")
            _append_unique(user_visible_warnings, "洗衣机需要补充本月使用次数后才能完成估算。")
        elif field in {"power_w", "input_power_w"}:
            _append_unique(review_reasons, "输入功率字段可能识别不准")
            _append_unique(recommended_next_input, "manual_power")
            _append_unique(recommended_next_input, "retake_photo")
            _append_unique(user_visible_warnings, "建议补拍清晰铭牌，或手动填写功率后继续。")
        elif field in {"hours_per_day", "days"}:
            _append_unique(review_reasons, "缺少使用时长信息")
            _append_unique(recommended_next_input, "confirm_usage_hours")
            _append_unique(user_visible_warnings, "请补充每天使用时长和计费天数。")
        else:
            _append_unique(review_reasons, "缺少关键字段")
            _append_unique(recommended_next_input, "confirm_usage_hours")
            _append_unique(user_visible_warnings, "请先补充缺失字段，再继续估算。")
    elif not success:
        if error_code == ERROR_INVALID_USAGE_INPUT and fallback_required:
            mark_needs_review()
        elif error_code == ERROR_INVALID_USAGE_INPUT:
            mode = "needs_user_input"
            status_text = "输入参数需要补充或修正后再试"
            if "cycle" in normalized_message:
                _append_unique(review_reasons, "缺少使用次数")
                _append_unique(recommended_next_input, "manual_cycles")
            if "hour" in normalized_message or "day" in normalized_message:
                _append_unique(review_reasons, "缺少使用时长信息")
                _append_unique(recommended_next_input, "confirm_usage_hours")
            if not recommended_next_input:
                _append_unique(review_reasons, "输入参数需要确认")
                _append_unique(recommended_next_input, "confirm_usage_hours")
            _append_unique(user_visible_warnings, "请先确认输入参数，再继续识别。")
        elif error_code == ERROR_INVALID_DEVICE_TYPE:
            mode = "needs_review"
            status_text = "设备类型需要确认后再识别"
            _append_unique(review_reasons, "设备类型可能需要确认")
            _append_unique(recommended_next_input, "confirm_device_type")
            _append_unique(user_visible_warnings, "请选择正确设备类型后重试。")
        elif error_code in {
            ERROR_OCR_RUNTIME,
            ERROR_POWER_NOT_FOUND,
            ERROR_INVALID_IMAGE,
            ERROR_IMAGE_DECODE_FAILED,
            ERROR_IMAGE_TOO_LARGE,
        } or fallback_required:
            mode = "fallback"
            status_text = "这次铭牌识别不够稳定，建议复核"
            _append_unique(review_reasons, "铭牌文字识别不够清晰")
            _append_unique(recommended_next_input, "retake_photo")
            _append_unique(user_visible_warnings, "建议在光线充足环境下重拍，并尽量正对铭牌。")
            if error_code == ERROR_POWER_NOT_FOUND:
                _append_unique(review_reasons, "输入功率字段可能识别不准")
                _append_unique(recommended_next_input, "manual_power")
                _append_unique(user_visible_warnings, "若重拍仍失败，可手动填写功率完成估算。")
        else:
            mode = "needs_review"
            status_text = "本次结果建议复核后再使用"
            _append_unique(review_reasons, "本次识别结果需要复核")
            _append_unique(recommended_next_input, "retake_photo")
    else:
        if decision_status == "needs_confirmation" or fallback_required:
            mark_needs_review()
            _append_unique(review_reasons, "铭牌文字识别不够清晰")
            _append_unique(recommended_next_input, "retake_photo")
            _append_unique(user_visible_warnings, "当前结果建议先复核铭牌后再作为最终依据。")
        if confidence is not None and confidence < CONF_THRESHOLD:
            mark_needs_review()
            _append_unique(review_reasons, "铭牌文字识别不够清晰")
            _append_unique(recommended_next_input, "retake_photo")
            _append_unique(user_visible_warnings, "关键字段置信度偏低，建议补拍后复核。")
        if isinstance(input_binding_risk_flags, list) and input_binding_risk_flags:
            mark_needs_review()
            _append_unique(review_reasons, "输入功率字段可能识别不准")
            _append_unique(recommended_next_input, "manual_power")
            _append_unique(user_visible_warnings, "功率字段存在冲突，建议手动确认功率。")
        if isinstance(season_missing_reasons, list) and "algorithm1_season_hit_missing" in season_missing_reasons:
            mark_needs_review()
            _append_unique(review_reasons, "季节耗电量字段不完整")
            _append_unique(user_visible_warnings, "未识别到完整季节耗电量，已使用定频估算路径。")

    if device_mismatch_warning:
        if mode == "confident":
            mode = "needs_review"
        _append_unique(review_reasons, "设备类型可能需要确认")
        _append_unique(recommended_next_input, "confirm_device_type")
        _append_unique(user_visible_warnings, "检测到设备类型可能与所选不一致，请确认。")

    if mode == "confident" and not user_visible_warnings:
        _append_unique(user_visible_warnings, "当前识别结果可直接用于本月估算。")

    if mode == "needs_review" and not review_reasons:
        _append_unique(review_reasons, "本次识别结果建议复核")
    if mode == "needs_user_input" and not review_reasons:
        _append_unique(review_reasons, "缺少关键字段")
    if mode == "fallback" and not review_reasons:
        _append_unique(review_reasons, "铭牌文字识别不够清晰")

    recommended_next_input = [x for x in recommended_next_input if x in NEXT_INPUT_ACTIONS]
    mode = mode if mode in DIAGNOSIS_MODES else "needs_review"

    return {
        "diagnosis_mode": mode,
        "user_visible_status": status_text,
        "review_reasons": review_reasons,
        "recommended_next_input": recommended_next_input,
        "user_visible_warnings": user_visible_warnings,
    }


def _store_result(request_id: str, payload: Dict[str, object]) -> None:
    RESULT_STORE[request_id] = payload
    if len(RESULT_STORE) > MAX_RESULT_STORE:
        oldest = next(iter(RESULT_STORE))
        RESULT_STORE.pop(oldest, None)


def _error_result(
    request_id: str,
    *,
    error_code: str,
    message: str,
    device_type: Optional[str] = None,
    detected_device_type: Optional[str] = None,
    algorithm_path: Optional[str] = None,
    field_candidates: Optional[List[Dict[str, object]]] = None,
    observability: Optional[Dict[str, object]] = None,
    needs_user_input: Optional[NeedsUserInput] = None,
    device_mismatch_warning: Optional[str] = None,
    debug_trace: Optional[Dict[str, object]] = None,
    fallback_required: bool = False,
    decision_status: Optional[str] = None,
) -> EstimateResponse:
    diagnosis_support = _derive_diagnosis_support(
        success=False,
        error_code=error_code,
        message=message,
        confidence=None,
        needs_user_input=needs_user_input,
        device_mismatch_warning=device_mismatch_warning,
        observability=observability,
        fallback_required=fallback_required,
        decision_status=decision_status,
    )
    status_contract = _build_status_contract(
        success=False,
        fallback_required=fallback_required,
        diagnosis_mode=str(diagnosis_support["diagnosis_mode"]),
        needs_user_input=needs_user_input,
        recommended_next_input=list(diagnosis_support["recommended_next_input"]),
        user_visible_status=str(diagnosis_support["user_visible_status"]),
        user_visible_warnings=list(diagnosis_support["user_visible_warnings"]),
        message=message,
        has_estimate_values=False,
    )
    return EstimateResponse(
        success=False,
        request_id=request_id,
        device_type=device_type,
        detected_device_type=detected_device_type,
        algorithm_path=algorithm_path,
        field_candidates=field_candidates or [],
        observability=observability or {},
        needs_user_input=NeedsUserInputModel(**needs_user_input.__dict__) if needs_user_input is not None else None,
        device_mismatch_warning=device_mismatch_warning,
        diagnosis_mode=str(diagnosis_support["diagnosis_mode"]),
        user_visible_status=str(diagnosis_support["user_visible_status"]),
        review_reasons=list(diagnosis_support["review_reasons"]),
        recommended_next_input=list(diagnosis_support["recommended_next_input"]),
        user_visible_warnings=list(diagnosis_support["user_visible_warnings"]),
        result_state=str(status_contract["result_state"]),
        save_allowed=bool(status_contract["save_allowed"]),
        user_status_title=str(status_contract["user_status_title"]),
        user_status_message=str(status_contract["user_status_message"]),
        next_input_codes=list(status_contract["next_input_codes"]),
        next_input_labels=list(status_contract["next_input_labels"]),
        debug_trace=debug_trace,
        error_code=error_code,
        fallback_required=fallback_required,
        message=message,
    )


def _build_result(
    request_id: str,
    device_type: str,
    detected_device_type: Optional[str],
    power_w: Optional[float],
    source: Optional[str],
    confidence: Optional[float],
    match_text: Optional[str],
    hours_per_day: float,
    days: int,
    landlord_rate_yuan_per_kwh: float,
    custom_device_name: Optional[str],
    exact_energy_kwh: Optional[float],
    algorithm_path: str,
    field_candidates: List[Dict[str, object]],
    observability: Dict[str, object],
    needs_user_input: Optional[NeedsUserInput] = None,
    device_mismatch_warning: Optional[str] = None,
    debug_trace: Optional[Dict[str, object]] = None,
    error_code: Optional[str] = None,
    fallback_required: bool = False,
    decision_status: Optional[str] = None,
) -> EstimateResponse:
    billing_power = power_w if power_w is not None else 100.0
    bill_result = estimate_simple_bill(
        power_w=billing_power,
        hours_per_day=hours_per_day,
        days=days,
        landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
        device_type=device_type,
        custom_device_name=custom_device_name,
        exact_energy_kwh=exact_energy_kwh,
    )
    diagnosis_support = _derive_diagnosis_support(
        success=True,
        error_code=error_code,
        message="ok",
        confidence=confidence,
        needs_user_input=needs_user_input,
        device_mismatch_warning=device_mismatch_warning,
        observability=observability,
        fallback_required=fallback_required,
        decision_status=decision_status,
    )
    status_contract = _build_status_contract(
        success=True,
        fallback_required=fallback_required,
        diagnosis_mode=str(diagnosis_support["diagnosis_mode"]),
        needs_user_input=needs_user_input,
        recommended_next_input=list(diagnosis_support["recommended_next_input"]),
        user_visible_status=str(diagnosis_support["user_visible_status"]),
        user_visible_warnings=list(diagnosis_support["user_visible_warnings"]),
        message="ok",
        has_estimate_values=True,
    )
    return EstimateResponse(
        success=True,
        request_id=request_id,
        device_type=device_type,
        detected_device_type=detected_device_type,
        power_w=round(power_w, 2) if power_w is not None else None,
        source=source,
        confidence=round(confidence, 4) if confidence is not None else None,
        match_text=match_text,
        energy=EnergyModel(**bill_result["energy"]),
        bill=BillModel(**bill_result["bill"]),
        algorithm_path=algorithm_path,
        field_candidates=field_candidates,
        observability=observability,
        needs_user_input=NeedsUserInputModel(**needs_user_input.__dict__) if needs_user_input is not None else None,
        device_mismatch_warning=device_mismatch_warning,
        diagnosis_mode=str(diagnosis_support["diagnosis_mode"]),
        user_visible_status=str(diagnosis_support["user_visible_status"]),
        review_reasons=list(diagnosis_support["review_reasons"]),
        recommended_next_input=list(diagnosis_support["recommended_next_input"]),
        user_visible_warnings=list(diagnosis_support["user_visible_warnings"]),
        result_state=str(status_contract["result_state"]),
        save_allowed=bool(status_contract["save_allowed"]),
        user_status_title=str(status_contract["user_status_title"]),
        user_status_message=str(status_contract["user_status_message"]),
        next_input_codes=list(status_contract["next_input_codes"]),
        next_input_labels=list(status_contract["next_input_labels"]),
        debug_trace=debug_trace,
        error_code=error_code,
        fallback_required=fallback_required,
        message="ok",
    )


def _debug_roi_box(shape: List[int], roi: Optional[RoiBox]) -> Optional[Dict[str, int]]:
    if roi is None:
        return None
    h, w = int(shape[0]), int(shape[1])
    x0 = max(0, min(w - 1, int(roi.x * w)))
    y0 = max(0, min(h - 1, int(roi.y * h)))
    x1 = max(x0 + 1, min(w, int((roi.x + roi.w) * w)))
    y1 = max(y0 + 1, min(h, int((roi.y + roi.h) * h)))
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1}


def _cleanup_debug_cache() -> None:
    DEBUG_CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    dirs = [p for p in DEBUG_CACHE_ROOT.iterdir() if p.is_dir()]
    if len(dirs) <= MAX_DEBUG_TRACE_DIRS:
        return
    dirs.sort(key=lambda p: p.stat().st_mtime)
    for old in dirs[: len(dirs) - MAX_DEBUG_TRACE_DIRS]:
        shutil.rmtree(old, ignore_errors=True)


def _save_debug_image(debug_dir: Path, name: str, image) -> Optional[str]:
    if image is None:
        return None
    debug_dir.mkdir(parents=True, exist_ok=True)
    path = debug_dir / name
    cv2.imwrite(str(path), image)
    return str(path)


_COOLING_CAPACITY_HINTS = ("制冷量", "冷量", "额定制冷量", "cooling")
_AC_FALLBACK_INPUT_MESSAGE = "Please input AC input power (W)"


def _candidate_key(candidate: FieldCandidate) -> Tuple[str, float, str, str]:
    return (candidate.field, round(float(candidate.value), 4), candidate.source_text, candidate.method)


def _candidate_payload(candidate: FieldCandidate, reason: str) -> Dict[str, object]:
    return {
        "field": candidate.field,
        "value": candidate.value,
        "score": candidate.score,
        "source_text": candidate.source_text,
        "method": candidate.method,
        "reason": reason,
    }


def _contains_cooling_capacity_semantic(text: str) -> bool:
    normalized = (text or "").lower()
    return any(token in normalized for token in _COOLING_CAPACITY_HINTS)


def _is_decimal_like(value: float, source_text: str) -> bool:
    if abs(value - round(value)) > 1e-6:
        return True
    return "." in source_text or ":" in source_text


def _is_conflicting_input_candidate(
    candidate: FieldCandidate,
    cooling_candidate: Optional[FieldCandidate],
    template_type: str,
) -> bool:
    if _contains_cooling_capacity_semantic(candidate.source_text):
        return True
    if template_type == "fixed_gb12021_3" and cooling_candidate is not None:
        if candidate.method == "label_rule" and abs(float(candidate.value) - float(cooling_candidate.value)) <= 1e-6:
            return True
    return False


def _apply_ac_candidate_safety_rules(
    candidates: List[FieldCandidate],
    best: Dict[str, FieldCandidate],
    template_type: str,
) -> Tuple[Dict[str, FieldCandidate], Dict[str, object]]:
    adjusted = dict(best)
    risk_flags: List[str] = []
    excluded_input_candidates: List[Dict[str, object]] = []
    switch_reasons: List[str] = []
    force_needs_confirmation = False

    def _exclude_field(field: str, reason: str) -> None:
        candidate = adjusted.get(field)
        if candidate is None:
            return
        if field in {"input_power_w", "rated_input_power_w", "max_input_power_w"}:
            excluded_input_candidates.append(_candidate_payload(candidate, reason))
        adjusted.pop(field, None)

    if template_type == "fixed_gb12021_3":
        current_eer = adjusted.get("eer_or_apf")
        if current_eer is not None and current_eer.value > 6.0:
            alt_eer_candidates = [
                c
                for c in candidates
                if c.field == "eer_or_apf"
                and c.score >= 0.55
                and 2.0 <= c.value <= 5.5
                and _is_decimal_like(c.value, c.source_text)
            ]
            if alt_eer_candidates:
                replacement_eer = max(alt_eer_candidates, key=lambda c: c.score)
                if _candidate_key(replacement_eer) != _candidate_key(current_eer):
                    adjusted["eer_or_apf"] = replacement_eer
                    risk_flags.append("eer_over_6_replaced")
                    switch_reasons.append(
                        f"eer_or_apf switched from {current_eer.value} to {replacement_eer.value} (2.0~5.5 decimal guard)"
                    )

    if template_type == "fixed_gb12021_3":
        current_input = adjusted.get("input_power_w")
        cooling_candidate = adjusted.get("cooling_capacity_w")
        if current_input is not None:
            semantic_conflict = _contains_cooling_capacity_semantic(current_input.source_text)
            equals_cooling = (
                cooling_candidate is not None
                and current_input.method == "label_rule"
                and abs(float(current_input.value) - float(cooling_candidate.value)) <= 1e-6
            )
            if semantic_conflict:
                risk_flags.append("input_from_cooling_capacity_text")
            if equals_cooling:
                risk_flags.append("input_equals_cooling_capacity")

            if semantic_conflict or equals_cooling:
                original_input = current_input
                _exclude_field("input_power_w", "excluded_input_conflict")
                _exclude_field("rated_input_power_w", "excluded_power_field_conflict")
                _exclude_field("max_input_power_w", "excluded_power_field_conflict")

                min_fallback_score = max(0.55, original_input.score - 0.12)
                fallback_pool = [
                    c
                    for c in candidates
                    if c.field == "input_power_w"
                    and c.score >= min_fallback_score
                    and 500.0 <= c.value <= 1500.0
                    and _candidate_key(c) != _candidate_key(original_input)
                    and not _is_conflicting_input_candidate(c, cooling_candidate, template_type)
                ]
                fallback_pool.sort(key=lambda c: c.score, reverse=True)

                if fallback_pool:
                    replacement_input = fallback_pool[0]
                    adjusted["input_power_w"] = replacement_input
                    switch_reasons.append(
                        f"input_power_w switched from {original_input.value} to {replacement_input.value} (conflict guard)"
                    )
                else:
                    force_needs_confirmation = True
                    risk_flags.append("input_fallback_missing")
                    switch_reasons.append("input_power_w excluded but no safe fallback in 500~1500W")

    return adjusted, {
        "input_binding_risk_flags": sorted(set(risk_flags)),
        "input_candidate_switch_reason": " | ".join(switch_reasons) if switch_reasons else None,
        "excluded_input_candidates": excluded_input_candidates,
        "force_needs_confirmation": force_needs_confirmation,
    }


@app.get("/", include_in_schema=False)
def root() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "upload.html"))


def _base_health_payload() -> Dict[str, object]:
    return {
        "success": True,
        "service": "fastapi-prototype",
        "ocr_engine": "paddleocr-slim",
        "ocr_ready": True,
        "supported_device_types": sorted(SUPPORTED_DEVICE_TYPES),
        "allowed_usage_modes": sorted(ALLOWED_USAGE_MODES),
        "threshold": CONF_THRESHOLD,
        "time": datetime.utcnow().isoformat(),
    }


def _run_deep_health_probe() -> Dict[str, object]:
    module_prefix = __package__ or "app"
    probe_module = f"{module_prefix}.runtime_probe"
    cmd = [sys.executable, "-m", probe_module, "--mode", "deep"]
    started_at = perf_counter()
    diagnostics = collect_runtime_diagnostics()
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=DEEP_HEALTH_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "pass": False,
            "status": "timeout",
            "returncode": None,
            "elapsed_ms": round((perf_counter() - started_at) * 1000.0, 2),
            "stderr_tail": (exc.stderr or "")[-1200:],
            "stdout_tail": (exc.stdout or "")[-1200:],
            "reason": f"deep probe timeout after {DEEP_HEALTH_TIMEOUT_SECONDS}s",
            "diagnostics": diagnostics,
        }
    except Exception as exc:
        return {
            "pass": False,
            "status": "spawn_error",
            "returncode": None,
            "elapsed_ms": round((perf_counter() - started_at) * 1000.0, 2),
            "stderr_tail": "",
            "stdout_tail": "",
            "reason": f"deep probe spawn failed: {exc}",
            "diagnostics": diagnostics,
        }

    stdout_text = (completed.stdout or "").strip()
    stderr_text = (completed.stderr or "").strip()
    payload: Dict[str, object] = {}
    if stdout_text:
        lines = [x for x in stdout_text.splitlines() if x.strip()]
        candidate = lines[-1] if lines else ""
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                payload = parsed
        except Exception:
            payload = {}

    probe_success = bool(payload.get("success")) and completed.returncode == 0
    reason = ""
    if not probe_success:
        if completed.returncode in {132, -4}:
            reason = "SIGILL detected in OCR runtime probe (likely CPU instruction mismatch)"
        elif payload.get("error"):
            reason = str(payload["error"])
        else:
            reason = f"deep probe failed with returncode={completed.returncode}"

    return {
        "pass": probe_success,
        "status": "ok" if probe_success else "failed",
        "returncode": completed.returncode,
        "elapsed_ms": round((perf_counter() - started_at) * 1000.0, 2),
        "stdout_tail": stdout_text[-1200:],
        "stderr_tail": stderr_text[-1200:],
        "reason": reason,
        "payload": payload,
        "diagnostics": diagnostics,
    }


@app.get("/api/v1/health")
def health(deep: bool = Query(False)) -> Dict[str, object]:
    base = _base_health_payload()
    if not deep:
        base["check_mode"] = "startup_only"
        return base

    deep_probe = _run_deep_health_probe()
    base["check_mode"] = "deep"
    base["ocr_ready"] = bool(deep_probe.get("pass"))
    base["deep_health"] = deep_probe
    return base


@app.get("/api/v1/health/deep")
def health_deep() -> Dict[str, object]:
    return health(deep=True)


@app.post("/api/v1/billing/simple", response_model=EstimateResponse)
def billing_simple(payload: BillingSimpleRequest) -> EstimateResponse:
    request_id = f"manual-{uuid.uuid4().hex[:10]}"
    if payload.device_type not in SUPPORTED_DEVICE_TYPES:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_DEVICE_TYPE,
            message=f"unsupported device_type: {payload.device_type}",
            device_type=payload.device_type,
            observability={
                "request_id": request_id,
                "selected_device_type": payload.device_type,
                "effective_device_type": payload.device_type,
                "detected_device_type": None,
                "elapsed_ms": 0.0,
                "used_branch": "manual",
                "candidate_count": 0,
                "algorithm_path": "manual",
                "fallback_reason": ERROR_INVALID_DEVICE_TYPE,
            },
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    ok, msg = validate_manual_power_range(payload.power_w)
    if not ok:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_USAGE_INPUT,
            message=msg,
            device_type=payload.device_type,
            observability={
                "request_id": request_id,
                "selected_device_type": payload.device_type,
                "effective_device_type": payload.device_type,
                "detected_device_type": None,
                "elapsed_ms": 0.0,
                "used_branch": "manual",
                "candidate_count": 0,
                "algorithm_path": "manual",
                "fallback_reason": ERROR_INVALID_USAGE_INPUT,
            },
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    result = _build_result(
        request_id=request_id,
        device_type=payload.device_type,
        detected_device_type=payload.device_type,
        power_w=payload.power_w,
        source="manual",
        confidence=1.0,
        match_text="manual input",
        hours_per_day=payload.hours_per_day,
        days=payload.days,
        landlord_rate_yuan_per_kwh=payload.landlord_rate_yuan_per_kwh,
        custom_device_name=payload.custom_device_name,
        exact_energy_kwh=None,
        algorithm_path="manual",
        field_candidates=[],
        observability={
            "request_id": request_id,
            "selected_device_type": payload.device_type,
            "effective_device_type": payload.device_type,
            "detected_device_type": payload.device_type,
            "elapsed_ms": 0.0,
            "used_branch": "manual",
            "candidate_count": 0,
            "algorithm_path": "manual",
            "fallback_reason": None,
            "branch": "manual",
        },
        decision_status="auto_applied",
    )
    _store_result(request_id, result.model_dump())
    return result


@app.post("/api/v1/prototype/estimate", response_model=EstimateResponse)
async def estimate(
    image: UploadFile = File(...),
    hours_per_day: float = Form(8.0),
    days: int = Form(30),
    landlord_rate_yuan_per_kwh: float = Form(1.5),
    cycles_raw: Optional[str] = Form(None, alias="cycles"),
    usage_mode: Optional[str] = Form(None),
    device_type: str = Form("CUSTOM"),
    custom_device_name: Optional[str] = Form(None),
    image_source: Optional[str] = Form("file"),
    capture_width_raw: Optional[str] = Form(None, alias="capture_width"),
    capture_height_raw: Optional[str] = Form(None, alias="capture_height"),
    capture_mime: Optional[str] = Form(None),
    capture_size_bytes_raw: Optional[str] = Form(None, alias="capture_size_bytes"),
    roi_x: Optional[float] = Form(None),
    roi_y: Optional[float] = Form(None),
    roi_w: Optional[float] = Form(None),
    roi_h: Optional[float] = Form(None),
    debug: bool = Form(False),
) -> EstimateResponse:
    request_id = f"ocr-{uuid.uuid4().hex[:10]}"
    started_at = perf_counter()
    debug_trace: Optional[Dict[str, object]] = None
    debug_dir: Optional[Path] = None
    timing_ms: Dict[str, float] = {
        "request_read_ms": 0.0,
        "upload_ms": 0.0,
        "preprocess_ms": 0.0,
        "ocr_ms": 0.0,
        "parse_ms": 0.0,
        "billing_ms": 0.0,
    }

    def elapsed_ms() -> float:
        return round((perf_counter() - started_at) * 1000.0, 2)

    def timing_payload() -> Dict[str, float]:
        payload = {k: round(float(v), 2) for k, v in timing_ms.items()}
        payload["total_ms"] = elapsed_ms()
        return payload

    def build_observability(
        *,
        effective_device_type: Optional[str] = None,
        detected_device_type: Optional[str] = None,
        used_branch: Optional[str] = None,
        candidate_count: int = 0,
        algorithm_path: Optional[str] = None,
        fallback_reason: Optional[str] = None,
        extras: Optional[Dict[str, object]] = None,
    ) -> Dict[str, object]:
        payload: Dict[str, object] = {
            "request_id": request_id,
            "selected_device_type": device_type,
            "effective_device_type": effective_device_type or device_type,
            "detected_device_type": detected_device_type,
            "elapsed_ms": elapsed_ms(),
            "used_branch": used_branch,
            "candidate_count": candidate_count,
            "algorithm_path": algorithm_path,
            "fallback_reason": fallback_reason,
            "timing_ms": timing_payload(),
        }
        if extras:
            payload.update(extras)
        return payload

    upload_warnings: List[str] = []
    source_normalized = (image_source or "file").strip().lower() or "file"
    if source_normalized not in {"file", "camera"}:
        upload_warnings.append(f"unsupported_image_source:{source_normalized}")
        source_normalized = "file"

    capture_mime_normalized = capture_mime.strip().lower() if capture_mime is not None and capture_mime.strip() else None

    def parse_optional_int(raw_value: Optional[str], field_name: str) -> Optional[int]:
        if raw_value is None:
            return None
        normalized = raw_value.strip()
        if not normalized:
            return None
        try:
            return int(normalized)
        except ValueError:
            upload_warnings.append(f"{field_name}_invalid:{raw_value}")
            return None

    capture_width = parse_optional_int(capture_width_raw, "capture_width")
    capture_height = parse_optional_int(capture_height_raw, "capture_height")
    capture_size_bytes = parse_optional_int(capture_size_bytes_raw, "capture_size_bytes")

    if capture_width is not None and capture_width < 200:
        upload_warnings.append(f"capture_width_too_small:{capture_width}")
    if capture_height is not None and capture_height < 200:
        upload_warnings.append(f"capture_height_too_small:{capture_height}")
    if source_normalized == "camera" and capture_size_bytes is None:
        upload_warnings.append("camera_capture_size_bytes_missing")

    def upload_meta(
        *,
        upload_size_bytes: Optional[int] = None,
        image_decode_success: Optional[bool] = None,
        image_decode_shape: Optional[List[int]] = None,
    ) -> Dict[str, object]:
        return {
            "image_source": source_normalized,
            "upload_filename": image.filename,
            "upload_content_type": image.content_type,
            "upload_size_bytes": upload_size_bytes,
            "capture_width": capture_width,
            "capture_height": capture_height,
            "capture_mime": capture_mime_normalized,
            "capture_size_bytes": capture_size_bytes,
            "image_decode_success": image_decode_success,
            "image_decode_shape": image_decode_shape,
            "upload_warnings": list(upload_warnings),
        }

    if capture_mime_normalized is not None and capture_mime_normalized not in ALLOWED_CAPTURE_MIME:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_IMAGE,
            message=f"invalid capture_mime: {capture_mime_normalized}",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_INVALID_IMAGE,
                extras=upload_meta(image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    if device_type not in SUPPORTED_DEVICE_TYPES:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_DEVICE_TYPE,
            message=f"unsupported device_type: {device_type}",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_INVALID_DEVICE_TYPE,
                extras=upload_meta(image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    if not (0 < hours_per_day <= 24):
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_USAGE_INPUT,
            message="hours_per_day must be > 0 and <= 24",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_INVALID_USAGE_INPUT,
                extras=upload_meta(image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    if not (1 <= days <= 31):
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_USAGE_INPUT,
            message="days must be in range 1-31",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_INVALID_USAGE_INPUT,
                extras=upload_meta(image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    if not (0 < landlord_rate_yuan_per_kwh <= 10):
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_USAGE_INPUT,
            message="landlord_rate_yuan_per_kwh must be > 0 and <= 10",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_INVALID_USAGE_INPUT,
                extras=upload_meta(image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    if usage_mode is not None and usage_mode not in ALLOWED_USAGE_MODES:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_USAGE_INPUT,
            message=f"usage_mode must be one of {sorted(ALLOWED_USAGE_MODES)}",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_INVALID_USAGE_INPUT,
                extras=upload_meta(image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    cycles: Optional[int] = None
    if cycles_raw is not None:
        normalized_cycles = cycles_raw.strip()
        if normalized_cycles:
            try:
                cycles = int(normalized_cycles)
            except ValueError:
                response = _error_result(
                    request_id=request_id,
                    error_code=ERROR_INVALID_USAGE_INPUT,
                    message="cycles must be a positive integer when provided",
                    device_type=device_type,
                    observability=build_observability(
                        fallback_reason=ERROR_INVALID_USAGE_INPUT,
                        extras=upload_meta(image_decode_success=False),
                    ),
                    fallback_required=False,
                )
                _store_result(request_id, response.model_dump())
                return response

            if cycles <= 0:
                response = _error_result(
                    request_id=request_id,
                    error_code=ERROR_INVALID_USAGE_INPUT,
                    message="cycles must be > 0 when provided",
                    device_type=device_type,
                    observability=build_observability(
                        fallback_reason=ERROR_INVALID_USAGE_INPUT,
                        extras=upload_meta(image_decode_success=False),
                    ),
                    fallback_required=False,
                )
                _store_result(request_id, response.model_dump())
                return response

    request_read_started = perf_counter()
    raw = await image.read()
    timing_ms["request_read_ms"] = round((perf_counter() - request_read_started) * 1000.0, 2)
    timing_ms["upload_ms"] = timing_ms["request_read_ms"]
    upload_size_bytes = len(raw)
    if not raw:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_INVALID_IMAGE,
            message="empty image",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_INVALID_IMAGE,
                extras=upload_meta(upload_size_bytes=upload_size_bytes, image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    if len(raw) > MAX_IMAGE_BYTES:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_IMAGE_TOO_LARGE,
            message=f"image too large, max bytes={MAX_IMAGE_BYTES}",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_IMAGE_TOO_LARGE,
                extras=upload_meta(upload_size_bytes=upload_size_bytes, image_decode_success=False),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    roi = None
    if None not in (roi_x, roi_y, roi_w, roi_h):
        try:
            roi = RoiBox(x=float(roi_x), y=float(roi_y), w=float(roi_w), h=float(roi_h))
        except Exception:
            response = _error_result(
                request_id=request_id,
                error_code=ERROR_INVALID_USAGE_INPUT,
                message="invalid roi inputs",
                device_type=device_type,
                observability=build_observability(
                    fallback_reason=ERROR_INVALID_USAGE_INPUT,
                    extras=upload_meta(upload_size_bytes=upload_size_bytes, image_decode_success=False),
                ),
                fallback_required=False,
            )
            _store_result(request_id, response.model_dump())
            return response

    image_decode_shape: Optional[List[int]] = None
    try:
        img = decode_image_bytes(raw)
        if getattr(img, "shape", None) is not None:
            image_decode_shape = [int(x) for x in list(img.shape)]
    except Exception:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_IMAGE_DECODE_FAILED,
            message="image decode failed",
            device_type=device_type,
            observability=build_observability(
                fallback_reason=ERROR_IMAGE_DECODE_FAILED,
                extras=upload_meta(
                    upload_size_bytes=upload_size_bytes,
                    image_decode_success=False,
                    image_decode_shape=image_decode_shape,
                ),
            ),
            fallback_required=False,
        )
        _store_result(request_id, response.model_dump())
        return response

    if debug:
        _cleanup_debug_cache()
        debug_dir = DEBUG_CACHE_ROOT / request_id
        image_info = {
            "original_width": int(img.shape[1]),
            "original_height": int(img.shape[0]),
            "uploaded_size_bytes": upload_size_bytes,
        }
        debug_trace = {
            "image_info": image_info,
            "preprocess_trace": {
                "roi_input": None if roi is None else {"x": roi.x, "y": roi.y, "w": roi.w, "h": roi.h},
                "perspective_rectified": False,
                "rectified_success": False,
                "used_branch": None,
                "crop_box": _debug_roi_box([int(img.shape[0]), int(img.shape[1])], roi),
                "crop_width": None,
                "crop_height": None,
                "resize_applied": False,
            },
            "ocr_trace": {"raw_lines": [], "line_count": 0},
            "ac_field_trace": {},
            "routing_trace": {},
            "billing_trace": {
                "hours_per_day": hours_per_day,
                "days": days,
                "rate": landlord_rate_yuan_per_kwh,
                "monthly_kwh": None,
                "monthly_yuan": None,
            },
            "debug_images": {
                "original_image": _save_debug_image(debug_dir, "01_original.png", img),
                "roi_cropped_image": None,
                "rectified_image": None,
                "final_ocr_input_image": None,
            },
        }

    debug_branch_compare: Optional[Dict[str, object]] = None
    ac_binding_trace: Dict[str, object] = {
        "input_binding_risk_flags": [],
        "input_candidate_switch_reason": None,
        "excluded_input_candidates": [],
        "force_needs_confirmation": False,
    }
    async with OCR_SEMAPHORE:
        try:
            preprocess_started = perf_counter()
            selected_raw, used_branch, rectify_meta = choose_ocr_branch(img)
            small_label_mode = bool(rectify_meta.get("small_label_mode", False))
            if debug and debug_trace is not None:
                debug_trace["preprocess_trace"]["used_branch"] = used_branch
                debug_trace["preprocess_trace"]["perspective_rectified"] = used_branch == "rectified"
                debug_trace["preprocess_trace"]["rectified_success"] = used_branch == "rectified"
                debug_trace["debug_images"]["rectified_image"] = _save_debug_image(
                    debug_dir, "02_rectified.png", selected_raw if used_branch == "rectified" else None
                )
                roi_box = _debug_roi_box([int(selected_raw.shape[0]), int(selected_raw.shape[1])], roi)
                if roi_box is not None:
                    debug_trace["preprocess_trace"]["crop_width"] = int(roi_box["x1"] - roi_box["x0"])
                    debug_trace["preprocess_trace"]["crop_height"] = int(roi_box["y1"] - roi_box["y0"])
                    debug_trace["debug_images"]["roi_cropped_image"] = _save_debug_image(
                        debug_dir, "03_roi_crop.png", selected_raw[roi_box["y0"]:roi_box["y1"], roi_box["x0"]:roi_box["x1"]]
                    )
                debug_trace["preprocess_trace"]["resize_applied"] = bool(small_label_mode or used_branch == "rectified")
            if small_label_mode:
                # In small-label rectified mode, frontend ROI can cut off bottom rows (season numbers).
                selected = preprocess_small_label_image(selected_raw, None)
            else:
                selected = preprocess_image(selected_raw, roi, upsample_small=(used_branch == "rectified"))
            timing_ms["preprocess_ms"] = round((perf_counter() - preprocess_started) * 1000.0, 2)
            if debug and debug_trace is not None:
                debug_trace["debug_images"]["final_ocr_input_image"] = _save_debug_image(
                    debug_dir, "04_final_ocr_input.png", selected
                )
            ocr_started = perf_counter()
            lines = run_ocr(selected)
            timing_ms["ocr_ms"] = round((perf_counter() - ocr_started) * 1000.0, 2)
            if debug and debug_trace is not None:
                ocr_h = max(1.0, float(selected.shape[0]))
                ocr_w = max(1.0, float(selected.shape[1]))
                debug_trace["ocr_trace"] = {
                    "line_count": len(lines),
                    "raw_lines": [
                        {
                            "text": ln.text,
                            "confidence": ln.confidence,
                            "box": {"x1": ln.x0, "y1": ln.y0, "x2": ln.x1, "y2": ln.y1},
                            "center_x": ln.cx,
                            "center_y": ln.cy,
                            "normalized_x": round(float(ln.cx / ocr_w), 4),
                            "normalized_y": round(float(ln.cy / ocr_h), 4),
                        }
                        for ln in lines
                    ],
                }
        except Exception as exc:
            response = _error_result(
                request_id=request_id,
                error_code=ERROR_OCR_RUNTIME,
                message=f"ocr runtime error: {exc}",
                device_type=device_type,
                debug_trace=debug_trace,
                observability=build_observability(
                    used_branch=locals().get("used_branch"),
                    fallback_reason=ERROR_OCR_RUNTIME,
                    extras={
                        "rectify_meta": locals().get("rectify_meta"),
                        **upload_meta(
                            upload_size_bytes=upload_size_bytes,
                            image_decode_success=True,
                            image_decode_shape=image_decode_shape,
                        ),
                    },
                ),
                fallback_required=True,
            )
            _store_result(request_id, response.model_dump())
            return response

        parse_started = perf_counter()
        detected_device_type, detected_score, detection_scores = detect_device_type(lines)
        effective_device_type, mismatch_warning = resolve_device_routing(
            selected_device_type=device_type,
            detected_device_type=detected_device_type,
            detected_score=detected_score,
        )
        module = get_device_module(effective_device_type)
        candidate_context: Dict[str, object] = {}
        candidates = module.build_candidates(lines, context=candidate_context)
        best = module.pick_best(candidates, min_score=0.55)
        if effective_device_type == "AIR_CONDITIONER_INVERTER":
            best, ac_binding_trace = _apply_ac_candidate_safety_rules(
                candidates=candidates,
                best=best,
                template_type=str(candidate_context.get("template_type", "unknown")),
            )
        usage = UsageContext(
            hours_per_day=hours_per_day,
            days=days,
            cycles=cycles,
            usage_mode=usage_mode,
            selected_device_type=device_type,
            effective_device_type=effective_device_type,
        )
        decision = module.route_algorithm(best, usage)
        if (
            effective_device_type == "AIR_CONDITIONER_INVERTER"
            and bool(ac_binding_trace.get("force_needs_confirmation"))
            and decision.algorithm_path in {"none", "algorithm2"}
        ):
            decision.algorithm_path = "algorithm2"
            decision.power_w = None
            decision.source = None
            decision.match_text = None
            decision.exact_energy_kwh = None
            decision.status = "needs_confirmation"
            decision.message = "input power candidate ambiguous, manual confirmation required"
            decision.needs_user_input = NeedsUserInput(field="power_w", message=_AC_FALLBACK_INPUT_MESSAGE)
        timing_ms["parse_ms"] = round((perf_counter() - parse_started) * 1000.0, 2)
        if debug and effective_device_type == "AIR_CONDITIONER_INVERTER":
            try:
                branch_compare: Dict[str, object] = {"selected_branch": used_branch}
                alt_branch = "rectified" if used_branch == "original" else "original"
                if alt_branch == "rectified":
                    alt_raw, _, _ = choose_ocr_branch(img)
                    alt_selected = preprocess_image(alt_raw, roi, upsample_small=True)
                else:
                    alt_selected = preprocess_image(img, roi, upsample_small=False)
                alt_lines = run_ocr(alt_selected)
                alt_context: Dict[str, object] = {}
                alt_candidates = module.build_candidates(alt_lines, context=alt_context)
                alt_best = module.pick_best(alt_candidates, min_score=0.55)
                if effective_device_type == "AIR_CONDITIONER_INVERTER":
                    alt_best, _ = _apply_ac_candidate_safety_rules(
                        candidates=alt_candidates,
                        best=alt_best,
                        template_type=str(alt_context.get("template_type", "unknown")),
                    )
                alt_decision = module.route_algorithm(alt_best, usage)
                branch_compare["original"] = {
                    "line_count": len(lines) if used_branch == "original" else len(alt_lines),
                    "candidate_count": len(candidates) if used_branch == "original" else len(alt_candidates),
                    "algorithm_path": decision.algorithm_path if used_branch == "original" else alt_decision.algorithm_path,
                }
                branch_compare["rectified"] = {
                    "line_count": len(lines) if used_branch == "rectified" else len(alt_lines),
                    "candidate_count": len(candidates) if used_branch == "rectified" else len(alt_candidates),
                    "algorithm_path": decision.algorithm_path if used_branch == "rectified" else alt_decision.algorithm_path,
                }
                debug_branch_compare = branch_compare
            except Exception as exc:
                debug_branch_compare = {"error": f"branch_compare_failed: {exc}"}

    field_candidate_payload = [
        {
            "field": c.field,
            "value": c.value,
            "score": c.score,
            "label_similarity": c.label_similarity,
            "range_score": c.range_score,
            "unit_score": c.unit_score,
            "layout_score": c.layout_score,
            "ocr_conf_score": c.ocr_conf_score,
            "source_text": c.source_text,
            "template_score": c.template_score,
            "method": c.method,
        }
        for c in candidates
    ]
    if debug and debug_trace is not None:
        field_groups = {
            "cooling_season_kwh": [],
            "heating_season_kwh": [],
            "input_power_w": [],
            "rated_input_power_w": [],
            "max_input_power_w": [],
            "cooling_capacity_w": [],
            "eer_or_apf": [],
        }
        for c in field_candidate_payload:
            if c["field"] in field_groups:
                field_groups[c["field"]].append(c)
        y_vals = [ln.cy for ln in lines] or [0.0]
        x_vals = [ln.cx for ln in lines] or [0.0]
        min_y, max_y = min(y_vals), max(y_vals)
        min_x, max_x = min(x_vals), max(x_vals)
        y_span = max(1.0, max_y - min_y)
        x_span = max(1.0, max_x - min_x)
        template_type = str(candidate_context.get("template_type", "unknown"))
        if template_type == "fixed_gb12021_3":
            template_regions = {
                "eer_or_apf": {"y_range": [round(min_y + y_span * 0.18, 2), round(min_y + y_span * 0.38, 2)], "x_range": [round(min_x, 2), round(min_x + x_span * 0.55, 2)]},
                "input_power_w": {"y_range": [round(min_y + y_span * 0.35, 2), round(min_y + y_span * 0.62, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "cooling_capacity_w": {"y_range": [round(min_y + y_span * 0.40, 2), round(min_y + y_span * 0.78, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "seasonal_kwh": {"y_range": [round(min_y + y_span * 0.65, 2), round(max_y, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
            }
        elif template_type == "inverter_gb21455":
            template_regions = {
                "eer_or_apf": {"y_range": [round(min_y + y_span * 0.10, 2), round(min_y + y_span * 0.30, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "input_power_w": {"y_range": [round(min_y + y_span * 0.30, 2), round(min_y + y_span * 0.62, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "cooling_capacity_w": {"y_range": [round(min_y + y_span * 0.30, 2), round(min_y + y_span * 0.72, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "seasonal_kwh": {"y_range": [round(min_y + y_span * 0.58, 2), round(max_y, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
            }
        else:
            template_regions = {
                "eer_or_apf": {"y_range": [round(min_y, 2), round(min_y + y_span * 0.45, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "input_power_w": {"y_range": [round(min_y + y_span * 0.2, 2), round(max_y, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "cooling_capacity_w": {"y_range": [round(min_y + y_span * 0.2, 2), round(max_y, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
                "seasonal_kwh": {"y_range": [round(min_y + y_span * 0.55, 2), round(max_y, 2)], "x_range": [round(min_x, 2), round(max_x, 2)]},
            }
        rejected_candidates: List[Dict[str, object]] = []
        for c in field_candidate_payload:
            reason = "accepted"
            if c["field"] not in best:
                reason = "not_best_for_field"
            elif best[c["field"]].source_text != c["source_text"] or best[c["field"]].value != c["value"]:
                reason = "weaker_than_selected"
            if c["score"] < 0.55:
                reason = "score_below_min"
            if reason != "accepted":
                rejected_candidates.append(
                    {"field": c["field"], "value": c["value"], "score": c["score"], "reason": reason}
                )
        debug_trace["ac_field_trace"] = {
            "candidate_count": len(field_candidate_payload),
            "candidates": field_candidate_payload,
            "template_type": template_type,
            "template_regions": template_regions,
            "input_binding_risk_flags": ac_binding_trace.get("input_binding_risk_flags", []),
            "input_candidate_switch_reason": ac_binding_trace.get("input_candidate_switch_reason"),
            "excluded_input_candidates": ac_binding_trace.get("excluded_input_candidates", []),
            **field_groups,
        }
        special_bindings = {}
        for target in [3.47, 750.0, 2600.0]:
            hit = [c for c in field_candidate_payload if abs(float(c["value"]) - target) <= (0.02 if target < 10 else 5.0)]
            special_bindings[str(target)] = hit
        debug_trace["ac_field_trace"]["special_number_bindings"] = special_bindings
        debug_trace["routing_trace"] = {
            "selected_algorithm_path": decision.algorithm_path,
            "selected_power_w": decision.power_w,
            "selected_field_source": decision.source,
            "selected_power_origin": (
                "direct_from_ocr_field"
                if decision.source in {"season_kwh_1136", "ac_curve_dynamic", "ac_fixed_dynamic"}
                else "unknown"
            ),
            "selected_formula": (
                "algorithm1: power_w = (cooling_season_kwh / 1136) * 1000"
                if decision.algorithm_path == "algorithm1"
                else "algorithm2: E_day=(Pmax/1000)*t1 + (Prated*0.35/1000)*t2; power_w from exact_energy"
                if decision.algorithm_path == "algorithm2"
                else None
            ),
            "rejected_candidates": rejected_candidates,
            "input_binding_risk_flags": ac_binding_trace.get("input_binding_risk_flags", []),
            "input_candidate_switch_reason": ac_binding_trace.get("input_candidate_switch_reason"),
            "excluded_input_candidates": ac_binding_trace.get("excluded_input_candidates", []),
            "branch_compare": debug_branch_compare,
        }

    season_missing_reasons: List[str] = []
    if effective_device_type == "AIR_CONDITIONER_INVERTER":
        if "cooling_season_kwh" not in best:
            season_missing_reasons.append("cooling_season_kwh_missing")
        if "heating_season_kwh" not in best:
            season_missing_reasons.append("heating_season_kwh_missing")
        if decision.algorithm_path != "algorithm1":
            season_missing_reasons.append("algorithm1_season_hit_missing")

    fallback_reason = decision.message if decision.status != "auto_applied" else None
    observability = build_observability(
        effective_device_type=effective_device_type,
        detected_device_type=detected_device_type,
        used_branch=used_branch,
        candidate_count=len(candidates),
        algorithm_path=decision.algorithm_path,
        fallback_reason=fallback_reason,
        extras={
            "detected_device_score": detected_score,
            "device_detection_scores": detection_scores,
            "rectify_meta": rectify_meta,
            "small_label_mode": small_label_mode,
            "line_count": len(lines),
            "template_type": candidate_context.get("template_type", "unknown"),
            "template_score": candidate_context.get("template_score", 0.0),
            "template_candidate_count": candidate_context.get("template_candidate_count", 0),
            "label_candidate_count": candidate_context.get("label_candidate_count", 0),
            "season_missing_reasons": season_missing_reasons,
            "input_binding_risk_flags": ac_binding_trace.get("input_binding_risk_flags", []),
            "input_candidate_switch_reason": ac_binding_trace.get("input_candidate_switch_reason"),
            "excluded_input_candidates": ac_binding_trace.get("excluded_input_candidates", []),
            **upload_meta(
                upload_size_bytes=upload_size_bytes,
                image_decode_success=True,
                image_decode_shape=image_decode_shape,
            ),
        },
    )

    if decision.status == "rejected":
        error_code = ERROR_POWER_NOT_FOUND if "power not found" in decision.message.lower() else ERROR_INVALID_USAGE_INPUT
        response = _error_result(
            request_id=request_id,
            error_code=error_code,
            message=decision.message,
            device_type=effective_device_type,
            detected_device_type=detected_device_type,
            algorithm_path=decision.algorithm_path,
            field_candidates=field_candidate_payload,
            observability=observability,
            device_mismatch_warning=mismatch_warning,
            debug_trace=debug_trace,
            fallback_required=True,
            decision_status=decision.status,
        )
        _store_result(
            request_id,
            {
                **response.model_dump(),
                "ocr_text": "\n".join(x.text for x in lines),
            },
        )
        return response

    if decision.status == "needs_confirmation" and decision.needs_user_input is not None and decision.exact_energy_kwh is None:
        response = _error_result(
            request_id=request_id,
            error_code=ERROR_NEEDS_USER_INPUT,
            message=decision.message,
            device_type=effective_device_type,
            detected_device_type=detected_device_type,
            algorithm_path=decision.algorithm_path,
            field_candidates=field_candidate_payload,
            observability=observability,
            needs_user_input=decision.needs_user_input,
            device_mismatch_warning=mismatch_warning,
            debug_trace=debug_trace,
            fallback_required=True,
            decision_status=decision.status,
        )
        _store_result(
            request_id,
            {
                **response.model_dump(),
                "ocr_text": "\n".join(x.text for x in lines),
            },
        )
        return response

    if decision.status == "needs_confirmation":
        billing_started = perf_counter()
        response = _build_result(
            request_id=request_id,
            device_type=effective_device_type,
            detected_device_type=detected_device_type,
            power_w=decision.power_w,
            source=decision.source,
            confidence=decision.confidence,
            match_text=decision.match_text,
            hours_per_day=hours_per_day,
            days=days,
            landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
            custom_device_name=custom_device_name,
            exact_energy_kwh=decision.exact_energy_kwh,
            algorithm_path=decision.algorithm_path,
            field_candidates=field_candidate_payload,
            observability=observability,
            needs_user_input=decision.needs_user_input,
            device_mismatch_warning=mismatch_warning,
            debug_trace=debug_trace,
            error_code=ERROR_DEVICE_MISMATCH if mismatch_warning else None,
            fallback_required=True,
            decision_status=decision.status,
        )
        timing_ms["billing_ms"] = round((perf_counter() - billing_started) * 1000.0, 2)
        if response.observability is not None:
            response.observability["timing_ms"] = timing_payload()
        response.message = decision.message
        if debug and response.energy is not None and response.bill is not None and debug_trace is not None:
            debug_trace["billing_trace"]["monthly_kwh"] = response.energy.default_kwh
            debug_trace["billing_trace"]["monthly_yuan"] = response.bill.default_yuan
        _store_result(
            request_id,
            {
                **response.model_dump(),
                "ocr_text": "\n".join(x.text for x in lines),
            },
        )
        return response

    billing_started = perf_counter()
    response = _build_result(
        request_id=request_id,
        device_type=effective_device_type,
        detected_device_type=detected_device_type,
        power_w=decision.power_w,
        source=decision.source,
        confidence=decision.confidence,
        match_text=decision.match_text,
        hours_per_day=hours_per_day,
        days=days,
        landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
        custom_device_name=custom_device_name,
        exact_energy_kwh=decision.exact_energy_kwh,
        algorithm_path=decision.algorithm_path,
        field_candidates=field_candidate_payload,
        observability=observability,
        needs_user_input=decision.needs_user_input,
        device_mismatch_warning=mismatch_warning,
        debug_trace=debug_trace,
        error_code=ERROR_DEVICE_MISMATCH if mismatch_warning else None,
        fallback_required=False,
        decision_status=decision.status,
    )
    timing_ms["billing_ms"] = round((perf_counter() - billing_started) * 1000.0, 2)
    if response.observability is not None:
        response.observability["timing_ms"] = timing_payload()
    if debug and response.energy is not None and response.bill is not None and debug_trace is not None:
        debug_trace["billing_trace"]["monthly_kwh"] = response.energy.default_kwh
        debug_trace["billing_trace"]["monthly_yuan"] = response.bill.default_yuan
    _store_result(
        request_id,
        {
            **response.model_dump(),
            "ocr_text": "\n".join(x.text for x in lines),
        },
    )
    return response


@app.get("/api/v1/prototype/result/{request_id}")
def get_result(request_id: str) -> Dict[str, object]:
    data = RESULT_STORE.get(request_id)
    if not data:
        raise HTTPException(
            status_code=404,
            detail={
                "success": False,
                "request_id": request_id,
                "error_code": "INVALID_REQUEST_ID",
                "message": "request_id not found",
            },
        )
    return {"success": True, "request_id": request_id, "data": data}


@app.post("/api/v1/debug/ocr-trace", response_model=EstimateResponse)
async def debug_ocr_trace(
    image: UploadFile = File(...),
    hours_per_day: float = Form(8.0),
    days: int = Form(30),
    landlord_rate_yuan_per_kwh: float = Form(1.5),
    cycles_raw: Optional[str] = Form(None, alias="cycles"),
    usage_mode: Optional[str] = Form(None),
    device_type: str = Form("CUSTOM"),
    custom_device_name: Optional[str] = Form(None),
    image_source: Optional[str] = Form("file"),
    capture_width_raw: Optional[str] = Form(None, alias="capture_width"),
    capture_height_raw: Optional[str] = Form(None, alias="capture_height"),
    capture_mime: Optional[str] = Form(None),
    capture_size_bytes_raw: Optional[str] = Form(None, alias="capture_size_bytes"),
    roi_x: Optional[float] = Form(None),
    roi_y: Optional[float] = Form(None),
    roi_w: Optional[float] = Form(None),
    roi_h: Optional[float] = Form(None),
) -> EstimateResponse:
    return await estimate(
        image=image,
        hours_per_day=hours_per_day,
        days=days,
        landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
        cycles_raw=cycles_raw,
        usage_mode=usage_mode,
        device_type=device_type,
        custom_device_name=custom_device_name,
        image_source=image_source,
        capture_width_raw=capture_width_raw,
        capture_height_raw=capture_height_raw,
        capture_mime=capture_mime,
        capture_size_bytes_raw=capture_size_bytes_raw,
        roi_x=roi_x,
        roi_y=roi_y,
        roi_w=roi_w,
        roi_h=roi_h,
        debug=True,
    )


@app.get("/api/v1/ledger/devices", response_model=LedgerListResponse)
def list_ledger_devices() -> LedgerListResponse:
    state = LEDGER_SERVICE.list_state()
    return LedgerListResponse(success=True, devices=state.devices, summary=state.summary)


@app.post("/api/v1/ledger/devices", response_model=LedgerItemResponse)
def add_ledger_device(payload: LedgerCreateRequest) -> LedgerItemResponse:
    if (payload.estimate_result is None and payload.manual is None) or (
        payload.estimate_result is not None and payload.manual is not None
    ):
        raise HTTPException(
            status_code=422,
            detail={
                "success": False,
                "error_code": ERROR_LEDGER_INVALID_INPUT,
                "message": "provide exactly one of estimate_result or manual",
            },
        )
    try:
        if payload.estimate_result is not None:
            item = LEDGER_SERVICE.add_from_result_store(
                RESULT_STORE,
                request_id=payload.estimate_result.request_id,
                name=payload.estimate_result.name,
            )
        else:
            assert payload.manual is not None
            item = LEDGER_SERVICE.add_manual(
                name=payload.manual.name,
                device_type=payload.manual.device_type,
                monthly_kwh=payload.manual.monthly_kwh,
                monthly_yuan=payload.manual.monthly_yuan,
                power_w=payload.manual.power_w,
                hours_per_day=payload.manual.hours_per_day,
                days=payload.manual.days,
                landlord_rate_yuan_per_kwh=payload.manual.landlord_rate_yuan_per_kwh,
                cycles=payload.manual.cycles,
            )
    except LedgerError as exc:
        _raise_ledger_error(exc)
    return LedgerItemResponse(success=True, item=item)


@app.patch("/api/v1/ledger/devices/{device_id}", response_model=LedgerItemResponse)
def patch_ledger_device(device_id: str, payload: LedgerPatchRequest) -> LedgerItemResponse:
    try:
        item = LEDGER_SERVICE.patch_item(
            device_id,
            name=payload.name,
            hours_per_day=payload.hours_per_day,
            days=payload.days,
            landlord_rate_yuan_per_kwh=payload.landlord_rate_yuan_per_kwh,
            cycles=payload.cycles,
        )
    except LedgerError as exc:
        _raise_ledger_error(exc)
    return LedgerItemResponse(success=True, item=item)


@app.delete("/api/v1/ledger/devices/{device_id}")
def delete_ledger_device(device_id: str) -> Dict[str, object]:
    try:
        LEDGER_SERVICE.delete_item(device_id)
    except LedgerError as exc:
        _raise_ledger_error(exc)
    return {"success": True, "deleted_id": device_id}


@app.delete("/api/v1/ledger/devices")
def clear_ledger_devices() -> Dict[str, object]:
    LEDGER_SERVICE.clear()
    return {"success": True}


@app.post("/api/v1/agent/insights", response_model=AgentInsightsOutput)
def agent_insights(payload: AgentInsightsRequest) -> AgentInsightsOutput:
    service = _agent_service()
    return service.generate_insights(payload)


@app.post("/api/v1/agent/ask", response_model=AgentAskResponse)
def agent_ask(payload: AgentAskRequest) -> AgentAskResponse:
    service = _agent_ask_service()
    return service.ask(payload)


@app.post("/api/v1/rag/advice", response_model=RagAdviceResponse)
def rag_advice(payload: RagAdviceRequest) -> RagAdviceResponse:
    service = _rag_service()
    return service.generate(payload)


@app.post("/api/v1/qa/ask", response_model=QaAskResponse)
def qa_ask(payload: QaAskRequest) -> QaAskResponse:
    service = _qa_service()
    return service.ask(payload)
