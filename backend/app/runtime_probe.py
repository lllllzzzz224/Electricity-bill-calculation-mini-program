from __future__ import annotations

import argparse
import json
from typing import Dict

import numpy as np

from .ocr import run_ocr
from .ocr_runtime_diag import collect_runtime_diagnostics


def _build_probe_image() -> np.ndarray:
    # Small synthetic image for warm-up probe.
    img = np.zeros((64, 192, 3), dtype=np.uint8)
    img[:] = 255
    return img


def run_deep_probe() -> Dict[str, object]:
    diag = collect_runtime_diagnostics()
    try:
        image = _build_probe_image()
        lines = run_ocr(image)
        return {
            "success": True,
            "probe_type": "ocr_warmup",
            "line_count": len(lines),
            "diagnostics": diag,
        }
    except Exception as exc:
        return {
            "success": False,
            "probe_type": "ocr_warmup",
            "error": str(exc),
            "diagnostics": diag,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run OCR runtime deep probe.")
    parser.add_argument("--mode", default="deep", choices=["deep", "diag"], help="Probe mode.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print output JSON.")
    args = parser.parse_args()

    if args.mode == "diag":
        payload: Dict[str, object] = {"success": True, "diagnostics": collect_runtime_diagnostics()}
    else:
        payload = run_deep_probe()

    if args.pretty:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
