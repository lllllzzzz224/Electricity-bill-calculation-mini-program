from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np


@dataclass
class RoiBox:
    x: float
    y: float
    w: float
    h: float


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


def preprocess_image(image: np.ndarray, roi: Optional[RoiBox]) -> np.ndarray:
    cropped = _apply_roi(image, roi)
    gray = cv2.cvtColor(cropped, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    denoised = cv2.fastNlMeansDenoising(enhanced, None, h=10, templateWindowSize=7, searchWindowSize=21)
    return denoised

