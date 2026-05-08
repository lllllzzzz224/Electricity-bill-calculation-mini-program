from __future__ import annotations

import os
import uuid
import asyncio
from datetime import datetime
from typing import Dict, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .billing import estimate_simple_bill, validate_manual_power_range
from .ocr import CONF_THRESHOLD, parse_power, run_ocr
from .preprocess import RoiBox, decode_image_bytes, preprocess_image

app = FastAPI(title="Electricity Bill Prototype API", version="0.1.0")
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
    custom_device_name: Optional[str] = None,
) -> EstimateResponse:
    bill_result = estimate_simple_bill(
        power_w=power_w,
        hours_per_day=hours_per_day,
        days=days,
        landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
        device_type=device_type,
        custom_device_name=custom_device_name,
    )
    return EstimateResponse(
        success=True,
        request_id=request_id,
        power_w=round(power_w, 2),
        source=source,
        confidence=round(confidence, 4),
        match_text=match_text,
        bill=BillModel(**bill_result["bill"]),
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
        proc = preprocess_image(img, roi)
        try:
            lines = run_ocr(proc)
        except Exception as exc:
            response = EstimateResponse(
                success=False,
                request_id=request_id,
                fallback_required=True,
                message=f"ocr runtime error: {exc}",
            )
            _store_result(request_id, response.model_dump())
            return response
        combined_text = "\n".join([line.text for line in lines])
        hit = parse_power(lines)

    if hit is None:
        response = EstimateResponse(
            success=False,
            request_id=request_id,
            fallback_required=True,
            message="power not found in OCR text",
        )
        _store_result(request_id, {
            **response.model_dump(),
            "ocr_text": combined_text,
        })
        return response

    if hit.confidence < CONF_THRESHOLD:
        response = EstimateResponse(
            success=False,
            request_id=request_id,
            power_w=round(hit.power_w, 2),
            source=hit.source,
            confidence=round(hit.confidence, 4),
            match_text=hit.match_text,
            fallback_required=True,
            message=f"confidence too low: {hit.confidence:.3f} < {CONF_THRESHOLD:.2f}",
        )
        _store_result(request_id, {
            **response.model_dump(),
            "ocr_text": combined_text,
        })
        return response

    response = _build_result(
        request_id=request_id,
        power_w=hit.power_w,
        source=hit.source,
        confidence=hit.confidence,
        match_text=hit.match_text,
        hours_per_day=hours_per_day,
        days=days,
        landlord_rate_yuan_per_kwh=landlord_rate_yuan_per_kwh,
        device_type=device_type,
        custom_device_name=custom_device_name,
    )
    _store_result(request_id, {
        **response.model_dump(),
        "ocr_text": combined_text,
    })
    return response


@app.get("/api/v1/prototype/result/{request_id}")
def get_result(request_id: str) -> Dict[str, object]:
    data = RESULT_STORE.get(request_id)
    if not data:
        raise HTTPException(status_code=404, detail="request_id not found")
    return {"success": True, "data": data}
