from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, List, Optional, Tuple


OCR_INIT_LOCK = Lock()
OCR_INSTANCE: Optional[Any] = None
CONF_THRESHOLD = float(os.getenv("OCR_CONF_THRESHOLD", "0.70"))
MODEL_DIR_CACHE: Optional[Tuple[str, str, str]] = None


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


OCR_IR_OPTIM = _env_bool("OCR_IR_OPTIM", False)
OCR_ENABLE_MKLDNN = _env_bool("OCR_ENABLE_MKLDNN", False)
OCR_CPU_THREADS = int(os.getenv("OCR_CPU_THREADS", "1"))


@dataclass
class TextLine:
    text: str
    confidence: float
    x0: float
    y0: float
    x1: float
    y1: float
    cx: float
    cy: float
    h: float


def _is_ascii_text(text: str) -> bool:
    return all(ord(ch) < 128 for ch in text)


def _resolve_windows_model_dirs() -> Optional[Tuple[str, str, str]]:
    global MODEL_DIR_CACHE
    if MODEL_DIR_CACHE is not None:
        return MODEL_DIR_CACHE
    if not sys.platform.startswith("win"):
        return None
    if _is_ascii_text(str(Path.home())):
        return None

    drive = os.getenv("OCR_MODEL_MIRROR_DRIVE", "O:")
    if not drive.endswith(":"):
        drive = f"{drive}:"
    backend_root = Path(__file__).resolve().parents[1]
    mirror_target = backend_root / "_cache" / "paddle_model_mirror"
    mirror_target.mkdir(parents=True, exist_ok=True)

    subst_exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "subst.exe"
    if subst_exe.exists():
        subprocess.run(
            [str(subst_exe), drive, str(mirror_target)],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    mapped_root = Path(f"{drive}\\")
    source_root = Path.home() / ".paddleocr" / "whl"
    dest_root = mapped_root / "models"
    paths = {
        "det": Path("det/ch/ch_PP-OCRv4_det_infer"),
        "rec": Path("rec/ch/ch_PP-OCRv4_rec_infer"),
        "cls": Path("cls/ch_ppocr_mobile_v2.0_cls_infer"),
    }
    for rel in paths.values():
        src = source_root / rel
        dst = dest_root / rel
        if not src.exists():
            return None
        if not (dst / "inference.pdmodel").exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
    MODEL_DIR_CACHE = (
        str(dest_root / paths["det"]),
        str(dest_root / paths["rec"]),
        str(dest_root / paths["cls"]),
    )
    return MODEL_DIR_CACHE


def _get_ocr_instance() -> Any:
    global OCR_INSTANCE
    if OCR_INSTANCE is not None:
        return OCR_INSTANCE
    with OCR_INIT_LOCK:
        if OCR_INSTANCE is None:
            from paddleocr import PaddleOCR

            model_dirs = _resolve_windows_model_dirs()
            common_kwargs = {
                "use_angle_cls": True,
                "lang": "ch",
                "show_log": False,
                "ir_optim": OCR_IR_OPTIM,
                "enable_mkldnn": OCR_ENABLE_MKLDNN,
                "cpu_threads": max(1, OCR_CPU_THREADS),
            }
            if model_dirs:
                OCR_INSTANCE = PaddleOCR(
                    **common_kwargs,
                    det_model_dir=model_dirs[0],
                    rec_model_dir=model_dirs[1],
                    cls_model_dir=model_dirs[2],
                )
            else:
                OCR_INSTANCE = PaddleOCR(**common_kwargs)
    return OCR_INSTANCE


def _line_from_item(item: object) -> Optional[TextLine]:
    try:
        text = str(item[1][0]).strip()
        conf = float(item[1][1])
        box = item[0]
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
    except Exception:
        return None
    if not text:
        return None
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    return TextLine(
        text=text,
        confidence=conf,
        x0=x0,
        y0=y0,
        x1=x1,
        y1=y1,
        cx=(x0 + x1) / 2.0,
        cy=(y0 + y1) / 2.0,
        h=max(1.0, y1 - y0),
    )


def _cluster_lines(tokens: List[TextLine]) -> List[TextLine]:
    if not tokens:
        return []
    tokens = sorted(tokens, key=lambda t: t.cy)
    hs = sorted([t.h for t in tokens])
    median_h = hs[len(hs) // 2] if hs else 16.0
    y_tol = max(8.0, min(26.0, median_h * 0.6))

    groups: List[List[TextLine]] = []
    for tk in tokens:
        if not groups:
            groups.append([tk])
            continue
        g = groups[-1]
        gy = sum(x.cy for x in g) / len(g)
        if abs(tk.cy - gy) <= y_tol:
            g.append(tk)
        else:
            groups.append([tk])

    merged: List[TextLine] = []
    for g in groups:
        g = sorted(g, key=lambda t: t.cx)
        text = " ".join(x.text for x in g).strip()
        if not text:
            continue
        x0 = min(x.x0 for x in g)
        y0 = min(x.y0 for x in g)
        x1 = max(x.x1 for x in g)
        y1 = max(x.y1 for x in g)
        merged.append(
            TextLine(
                text=text,
                confidence=min(x.confidence for x in g),
                x0=x0,
                y0=y0,
                x1=x1,
                y1=y1,
                cx=(x0 + x1) / 2.0,
                cy=(y0 + y1) / 2.0,
                h=max(1.0, y1 - y0),
            )
        )
    return merged


def run_ocr(image) -> List[TextLine]:
    mock_text = os.getenv("OCR_MOCK_TEXT", "").strip()
    if mock_text:
        return [
            TextLine(
                text=mock_text,
                confidence=0.99,
                x0=0.0,
                y0=0.0,
                x1=100.0,
                y1=20.0,
                cx=50.0,
                cy=10.0,
                h=20.0,
            )
        ]
    ocr = _get_ocr_instance()
    raw = ocr.ocr(image, cls=True)
    tokens: List[TextLine] = []
    if isinstance(raw, list):
        for block in raw:
            if not isinstance(block, list):
                continue
            for item in block:
                line = _line_from_item(item)
                if line is not None:
                    tokens.append(line)
    return _cluster_lines(tokens)
