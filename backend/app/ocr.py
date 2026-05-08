from __future__ import annotations

import os
import re
import tempfile
from dataclasses import dataclass
from threading import Lock
from typing import Any, List, Optional

import cv2


OCR_INIT_LOCK = Lock()
OCR_INSTANCE: Optional[Any] = None
CONF_THRESHOLD = float(os.getenv("OCR_CONF_THRESHOLD", "0.70"))


@dataclass
class TextLine:
    text: str
    confidence: float


@dataclass
class PowerMatch:
    power_w: float
    source: str
    confidence: float
    match_text: str


def _get_ocr_instance() -> Any:
    global OCR_INSTANCE
    if OCR_INSTANCE is not None:
        return OCR_INSTANCE
    with OCR_INIT_LOCK:
        if OCR_INSTANCE is None:
            from paddleocr import PaddleOCR
            OCR_INSTANCE = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
    return OCR_INSTANCE


def _extract_lines(raw_ocr: object) -> List[TextLine]:
    lines: List[TextLine] = []
    if not isinstance(raw_ocr, list):
        return lines
    for block in raw_ocr:
        if not isinstance(block, list):
            continue
        for item in block:
            try:
                text = str(item[1][0]).strip()
                conf = float(item[1][1])
            except Exception:
                continue
            if text:
                lines.append(TextLine(text=text, confidence=conf))
    return lines


def _parse_kw_w(lines: List[TextLine]) -> Optional[PowerMatch]:
    kw_pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(kW|KW|kw)")
    w_pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(W|w)")
    for line in lines:
        kw = kw_pattern.search(line.text)
        if kw:
            return PowerMatch(
                power_w=float(kw.group(1)) * 1000.0,
                source="kw",
                confidence=line.confidence,
                match_text=kw.group(0),
            )
    for line in lines:
        w = w_pattern.search(line.text)
        if w:
            return PowerMatch(
                power_w=float(w.group(1)),
                source="w",
                confidence=line.confidence,
                match_text=w.group(0),
            )
    return None


def _parse_vxa(lines: List[TextLine]) -> Optional[PowerMatch]:
    v_pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(V|v)")
    a_pattern = re.compile(r"(\d+(?:\.\d+)?)\s*(A|a)")
    for line in lines:
        v = v_pattern.search(line.text)
        a = a_pattern.search(line.text)
        if v and a:
            power = float(v.group(1)) * float(a.group(1))
            return PowerMatch(
                power_w=power,
                source="vxa",
                confidence=line.confidence,
                match_text=f"{v.group(0)} * {a.group(0)}",
            )
    return None


def parse_power(lines: List[TextLine]) -> Optional[PowerMatch]:
    return _parse_kw_w(lines) or _parse_vxa(lines)


def run_ocr(image) -> List[TextLine]:
    mock_text = os.getenv("OCR_MOCK_TEXT", "").strip()
    if mock_text:
        return [TextLine(text=mock_text, confidence=0.99)]

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        cv2.imwrite(tmp.name, image)
        tmp_path = tmp.name
    try:
        ocr = _get_ocr_instance()
        raw = ocr.ocr(tmp_path, cls=True)
        return _extract_lines(raw)
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
