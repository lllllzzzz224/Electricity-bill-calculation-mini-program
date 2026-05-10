from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .ac_algorithm import route_ac_algorithm
from .billing import estimate_simple_bill, validate_manual_power_range
from .field_candidates import build_field_candidates, pick_best_candidates
from .ocr import CONF_THRESHOLD, run_ocr
from .preprocess import RoiBox, choose_ocr_branch, decode_image_bytes, preprocess_image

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


class EstimateResponse(BaseModel):
    success: bool
    request_id: str
    power_w: Optional[float] = None
    source: Optional[str] = None
    confidence: Optional[float] = None
    match_text: Optional[str] = None
    bill: Optional[BillModel] = None
    algorithm_path: Optional[str] = None
    field_candidates: Optional[List[Dict[str, object]]] = None
    observability: Optional[Dict[str, object]] = None
    fallback_required: bool = False
    message: Optional[str] = None


class BillingSimpleRequest(BaseModel):
    power_w: float = Field(..., ge=100, le=5000)
    hours_per_day: float = Field(..., gt=0, le=24)
    days: int = Field(..., ge=1, le=31)
    landlord_rate_yuan_per_kwh: float = Field(..., gt=0, le=10)
    device_type: str = "CUSTOM"
    custom_device_name: Optional[str] = None


RESULT_STORE: Dict[str, Dict[str, object]] = {}
OCR_SEMAPHORE = asyncio.Semaphore(int(os.getenv("OCR_MAX_CONCURRENCY", "1")))
MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(6 * 1024 * 1024)))
MAX_RESULT_STORE = int(os.getenv("MAX_RESULT_STORE", "300"))


def _store_result(request_id: str, payload: Dict[str, object]) -> None:
    RESULT_STORE[request_id] = payload
    if len(RESULT_STORE) > MAX_RESULT_STORE:
        oldest = next(iter(RESULT_STORE))
        RESULT_STORE.pop(oldest, None)


def _build_result(
    request_id: str,
    power_w: float,
    source: str,
    confidence: float,
    match_text: str,
    hours_per_day: float,
    days: int,
    landlord_rate_yuan_per_kwh: float,
    device_type: str,
    custom_device_name: Optional[str],
    exact_energy_kwh: Optional[float],
    algorithm_path: str,
    field_candidates: List[Dict[str, object]],
    observability: Dict[str, object],
) -> EstimateResponse:
    bill_result = estimate_simple_bill(
        power_w=power_w,
        hours_per_day=hours_per_day,
        days=days,
        landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
        device_type=device_type,
        custom_device_name=custom_device_name,
        exact_energy_kwh=exact_energy_kwh,
    )
    return EstimateResponse(
        success=True,
        request_id=request_id,
        power_w=round(power_w, 2),
        source=source,
        confidence=round(confidence, 4),
        match_text=match_text,
        bill=BillModel(**bill_result["bill"]),
        algorithm_path=algorithm_path,
        field_candidates=field_candidates,
        observability=observability,
        fallback_required=False,
        message="ok",
    )


@app.get("/", include_in_schema=False)
def root() -> FileResponse:
    return FileResponse(os.path.join(STATIC_DIR, "upload.html"))


@app.get("/api/v1/health")
def health() -> Dict[str, object]:
    ocr_ready = True
    if not os.getenv("OCR_MOCK_TEXT"):
        try:
            __import__("paddleocr")
        except Exception:
            ocr_ready = False
    return {
        "success": True,
        "service": "fastapi-prototype",
        "ocr_engine": "paddleocr-slim",
        "ocr_ready": ocr_ready,
        "threshold": CONF_THRESHOLD,
        "time": datetime.utcnow().isoformat(),
    }


@app.post("/api/v1/billing/simple", response_model=EstimateResponse)
def billing_simple(payload: BillingSimpleRequest) -> EstimateResponse:
    ok, msg = validate_manual_power_range(payload.power_w)
    if not ok:
        raise HTTPException(status_code=422, detail=msg)
    request_id = f"manual-{uuid.uuid4().hex[:10]}"
    result = _build_result(
        request_id=request_id,
        power_w=payload.power_w,
        source="manual",
        confidence=1.0,
        match_text="manual input",
        hours_per_day=payload.hours_per_day,
        days=payload.days,
        landlord_rate_yuan_per_kwh=payload.landlord_rate_yuan_per_kwh,
        device_type=payload.device_type,
        custom_device_name=payload.custom_device_name,
        exact_energy_kwh=None,
        algorithm_path="manual",
        field_candidates=[],
        observability={"branch": "manual"},
    )
    _store_result(request_id, result.model_dump())
    return result


@app.post("/api/v1/prototype/estimate", response_model=EstimateResponse)
async def estimate(
    image: UploadFile = File(...),
    hours_per_day: float = Form(8.0),
    days: int = Form(30),
    landlord_rate_yuan_per_kwh: float = Form(1.5),
    device_type: str = Form("CUSTOM"),
    custom_device_name: Optional[str] = Form(None),
    roi_x: Optional[float] = Form(None),
    roi_y: Optional[float] = Form(None),
    roi_w: Optional[float] = Form(None),
    roi_h: Optional[float] = Form(None),
) -> EstimateResponse:
    request_id = f"ocr-{uuid.uuid4().hex[:10]}"
    raw = await image.read()
    if not raw:
        raise HTTPException(status_code=400, detail="empty image")
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail=f"image too large, max bytes={MAX_IMAGE_BYTES}")

    roi = None
    if None not in (roi_x, roi_y, roi_w, roi_h):
        roi = RoiBox(x=float(roi_x), y=float(roi_y), w=float(roi_w), h=float(roi_h))

    async with OCR_SEMAPHORE:
        img = decode_image_bytes(raw)
        selected_raw, used_branch, rectify_meta = choose_ocr_branch(img)
        selected = preprocess_image(selected_raw, roi, upsample_small=(used_branch == "rectified"))
        try:
            lines = run_ocr(selected)
        except Exception as exc:
            response = EstimateResponse(
                success=False,
                request_id=request_id,
                fallback_required=True,
                message=f"ocr runtime error: {exc}",
                observability={"used_branch": used_branch, "rectify_meta": rectify_meta},
            )
            _store_result(request_id, response.model_dump())
            return response

        candidate_context: Dict[str, object] = {}
        candidates = build_field_candidates(lines, context=candidate_context)
        best = pick_best_candidates(candidates, min_score=0.55)
        decision = route_ac_algorithm(best, hours_per_day=hours_per_day, days=days)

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
    season_missing_reasons: List[str] = []
    if "cooling_season_kwh" not in best:
        season_missing_reasons.append("cooling_season_kwh_missing")
    if "heating_season_kwh" not in best:
        season_missing_reasons.append("heating_season_kwh_missing")
    if decision.algorithm_path != "algorithm1":
        season_missing_reasons.append("algorithm1_season_hit_missing")
    observability = {
        "used_branch": used_branch,
        "rectify_meta": rectify_meta,
        "line_count": len(lines),
        "candidate_count": len(candidates),
        "template_type": candidate_context.get("template_type", "unknown"),
        "template_score": candidate_context.get("template_score", 0.0),
        "template_candidate_count": candidate_context.get("template_candidate_count", 0),
        "label_candidate_count": candidate_context.get("label_candidate_count", 0),
        "season_missing_reasons": season_missing_reasons,
    }

    if decision.status == "rejected" or decision.power_w is None or decision.source is None or decision.match_text is None:
        response = EstimateResponse(
            success=False,
            request_id=request_id,
            fallback_required=True,
            message=decision.message,
            algorithm_path=decision.algorithm_path,
            field_candidates=field_candidate_payload,
            observability=observability,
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
        response = _build_result(
            request_id=request_id,
            power_w=decision.power_w,
            source=decision.source,
            confidence=decision.confidence,
            match_text=decision.match_text,
            hours_per_day=hours_per_day,
            days=days,
            landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
            device_type=device_type,
            custom_device_name=custom_device_name,
            exact_energy_kwh=decision.exact_energy_kwh,
            algorithm_path=decision.algorithm_path,
            field_candidates=field_candidate_payload,
            observability=observability,
        )
        response.fallback_required = True
        response.message = decision.message
        _store_result(
            request_id,
            {
                **response.model_dump(),
                "ocr_text": "\n".join(x.text for x in lines),
            },
        )
        return response

    response = _build_result(
        request_id=request_id,
        power_w=decision.power_w,
        source=decision.source,
        confidence=decision.confidence,
        match_text=decision.match_text,
        hours_per_day=hours_per_day,
        days=days,
        landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
        device_type=device_type,
        custom_device_name=custom_device_name,
        exact_energy_kwh=decision.exact_energy_kwh,
        algorithm_path=decision.algorithm_path,
        field_candidates=field_candidate_payload,
        observability=observability,
    )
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
        raise HTTPException(status_code=404, detail="request_id not found")
    return {"success": True, "data": data}
