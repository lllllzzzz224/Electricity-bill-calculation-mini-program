from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import cv2
import numpy as np


@dataclass
class RoiBox:
    x: float
    y: float
    w: float
    h: float


def _order_quad_points(points: np.ndarray) -> np.ndarray:
    # points shape: (4, 2)
    s = points.sum(axis=1)
    d = np.diff(points, axis=1).reshape(-1)
    ordered = np.zeros((4, 2), dtype=np.float32)
    ordered[0] = points[np.argmin(s)]  # top-left
    ordered[2] = points[np.argmax(s)]  # bottom-right
    ordered[1] = points[np.argmin(d)]  # top-right
    ordered[3] = points[np.argmax(d)]  # bottom-left
    return ordered


def _safe_div(num: float, den: float) -> float:
    return num / den if den else 0.0


def decode_image_bytes(image_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("invalid image bytes")
    return image


def _apply_roi(image: np.ndarray, roi: Optional[RoiBox]) -> np.ndarray:
    if roi is None:
        return image
    h, w = image.shape[:2]
    x0 = max(0, min(w - 1, int(roi.x * w)))
    y0 = max(0, min(h - 1, int(roi.y * h)))
    x1 = max(x0 + 1, min(w, int((roi.x + roi.w) * w)))
    y1 = max(y0 + 1, min(h, int((roi.y + roi.h) * h)))
    return image[y0:y1, x0:x1]


def preprocess_image(image: np.ndarray, roi: Optional[RoiBox], upsample_small: bool = False) -> np.ndarray:
    cropped = _apply_roi(image, roi)
    if upsample_small and cropped.shape[1] < 800:
        scale = 800.0 / float(max(1, cropped.shape[1]))
        resized_h = max(1, int(cropped.shape[0] * scale))
        cropped = cv2.resize(cropped, (800, resized_h), interpolation=cv2.INTER_CUBIC)

    # Cap resolution before expensive denoising to keep CPU usage stable on low-spec servers.
    max_width = 1000
    if cropped.shape[1] > max_width:
        scale = max_width / float(cropped.shape[1])
        resized_h = max(1, int(cropped.shape[0] * scale))
        cropped = cv2.resize(cropped, (max_width, resized_h), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    denoised = cv2.fastNlMeansDenoising(enhanced, None, h=10, templateWindowSize=7, searchWindowSize=21)
    return denoised


def preprocess_small_label_image(image: np.ndarray, roi: Optional[RoiBox]) -> np.ndarray:
    cropped = _apply_roi(image, roi)

    # Small-label mode keeps more pixels for tiny distant text.
    target_width = 1400
    if cropped.shape[1] < target_width:
        scale = target_width / float(max(1, cropped.shape[1]))
        resized_h = max(1, int(cropped.shape[0] * scale))
        cropped = cv2.resize(cropped, (target_width, resized_h), interpolation=cv2.INTER_CUBIC)
    elif cropped.shape[1] > 1400:
        scale = 1400 / float(cropped.shape[1])
        resized_h = max(1, int(cropped.shape[0] * scale))
        cropped = cv2.resize(cropped, (1400, resized_h), interpolation=cv2.INTER_AREA)

    gray = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.6, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    blur = cv2.GaussianBlur(enhanced, (0, 0), 1.1)
    sharpened = cv2.addWeighted(enhanced, 1.65, blur, -0.65, 0)

    # Lighter denoise than default to avoid wiping thin strokes.
    denoised = cv2.fastNlMeansDenoising(sharpened, None, h=4, templateWindowSize=7, searchWindowSize=21)
    return denoised


def _detect_blue_quad(image: np.ndarray) -> Tuple[Optional[np.ndarray], Dict[str, float]]:
    if image is None or image.size == 0:
        return None, {"skew_score": 0.0, "area_ratio": 0.0}
    h, w = image.shape[:2]
    if h < 40 or w < 40:
        return None, {"skew_score": 0.0, "area_ratio": 0.0}

    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    lower_blue = np.array([95, 45, 40], dtype=np.uint8)
    upper_blue = np.array([140, 255, 255], dtype=np.uint8)
    mask = cv2.inRange(hsv, lower_blue, upper_blue)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None, {"skew_score": 0.0, "area_ratio": 0.0}

    contours = sorted(contours, key=cv2.contourArea, reverse=True)
    img_area = float(h * w)
    area_ratio = 0.0
    quad = None

    for cnt in contours[:6]:
        area = cv2.contourArea(cnt)
        if area < img_area * 0.02:
            continue
        area_ratio = max(area_ratio, float(area / img_area))
        peri = cv2.arcLength(cnt, True)
        for ratio in (0.015, 0.02, 0.03, 0.04, 0.05):
            approx = cv2.approxPolyDP(cnt, ratio * peri, True)
            if len(approx) == 4:
                quad = approx.reshape(4, 2).astype(np.float32)
                break
        if quad is not None:
            break

    if quad is None:
        return None, {"skew_score": 0.0, "area_ratio": round(area_ratio, 4)}

    src = _order_quad_points(quad)
    width_a = np.linalg.norm(src[2] - src[3])
    width_b = np.linalg.norm(src[1] - src[0])
    height_a = np.linalg.norm(src[1] - src[2])
    height_b = np.linalg.norm(src[0] - src[3])
    width_skew = abs(width_a - width_b) * _safe_div(1.0, max(width_a, width_b))
    height_skew = abs(height_a - height_b) * _safe_div(1.0, max(height_a, height_b))
    top_slope = abs(src[1][1] - src[0][1]) * _safe_div(1.0, max(width_b, 1.0))
    bottom_slope = abs(src[2][1] - src[3][1]) * _safe_div(1.0, max(width_a, 1.0))
    skew_score = max(width_skew, height_skew, top_slope, bottom_slope)

    return src, {
        "area_ratio": round(area_ratio, 4),
        "width_skew": round(float(width_skew), 4),
        "height_skew": round(float(height_skew), 4),
        "top_slope": round(float(top_slope), 4),
        "bottom_slope": round(float(bottom_slope), 4),
        "skew_score": round(float(skew_score), 4),
    }


def perspective_rectify_with_meta(image: np.ndarray) -> Tuple[Optional[np.ndarray], Dict[str, float]]:
    src, meta = _detect_blue_quad(image)
    if src is None:
        return None, meta

    width_a = np.linalg.norm(src[2] - src[3])
    width_b = np.linalg.norm(src[1] - src[0])
    height_a = np.linalg.norm(src[1] - src[2])
    height_b = np.linalg.norm(src[0] - src[3])
    out_w = int(max(width_a, width_b))
    out_h = int(max(height_a, height_b))
    if out_w < 40 or out_h < 40:
        return None, meta

    ratio = out_w / float(max(out_h, 1))
    if ratio < 0.4 or ratio > 2.5:
        return None, meta

    dst = np.array(
        [[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]],
        dtype=np.float32,
    )
    m = cv2.getPerspectiveTransform(src, dst)
    rectified = cv2.warpPerspective(image, m, (out_w, out_h))
    if rectified is None or rectified.size == 0:
        return None, meta
    return rectified, meta


def perspective_rectify(image: np.ndarray) -> Optional[np.ndarray]:
    rectified, _ = perspective_rectify_with_meta(image)
    return rectified


def choose_ocr_branch(
    image: np.ndarray,
    skew_threshold: float = 0.12,
    small_area_threshold: float = 0.05,
) -> Tuple[np.ndarray, str, Dict[str, float]]:
    rectified, meta = perspective_rectify_with_meta(image)
    if rectified is None:
        meta["small_label_mode"] = False
        return image, "original", meta
    skew_score = float(meta.get("skew_score", 0.0))
    area_ratio = float(meta.get("area_ratio", 0.0))
    if area_ratio > 0 and area_ratio < small_area_threshold:
        meta["small_label_mode"] = True
        return rectified, "rectified", meta
    if skew_score >= skew_threshold and area_ratio >= small_area_threshold:
        meta["small_label_mode"] = False
        return rectified, "rectified", meta
    meta["small_label_mode"] = False
    return image, "original", meta
