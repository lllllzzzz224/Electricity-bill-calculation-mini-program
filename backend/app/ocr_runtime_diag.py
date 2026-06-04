from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from importlib import metadata
from pathlib import Path
from typing import Dict, List, Optional


def _pkg_version(name: str) -> Optional[str]:
    try:
        return metadata.version(name)
    except Exception:
        return None


def _read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None


def _read_cpu_flags() -> List[str]:
    cpuinfo = _read_text(Path("/proc/cpuinfo"))
    if not cpuinfo:
        return []
    for line in cpuinfo.splitlines():
        if line.lower().startswith("flags"):
            _, _, raw_flags = line.partition(":")
            return [x.strip() for x in raw_flags.split() if x.strip()]
    return []


def _read_cpu_model() -> Optional[str]:
    cpuinfo = _read_text(Path("/proc/cpuinfo"))
    if not cpuinfo:
        return None
    for line in cpuinfo.splitlines():
        if line.lower().startswith("model name"):
            _, _, model = line.partition(":")
            return model.strip()
    return None


def _read_base_image_info() -> Dict[str, Optional[str]]:
    info: Dict[str, Optional[str]] = {
        "os_release_pretty_name": None,
        "debian_version": None,
        "kernel": platform.release(),
        "platform": platform.platform(),
    }
    os_release_text = _read_text(Path("/etc/os-release"))
    if os_release_text:
        for line in os_release_text.splitlines():
            if line.startswith("PRETTY_NAME="):
                info["os_release_pretty_name"] = line.split("=", 1)[1].strip().strip('"')
                break
    debian_version = _read_text(Path("/etc/debian_version"))
    if debian_version:
        info["debian_version"] = debian_version.strip()
    return info


def collect_runtime_diagnostics() -> Dict[str, object]:
    flags = _read_cpu_flags()
    return {
        "python_version": sys.version.replace("\n", " "),
        "python_executable": sys.executable,
        "paddlepaddle_version": _pkg_version("paddlepaddle"),
        "paddleocr_version": _pkg_version("paddleocr"),
        "opencv_version": _pkg_version("opencv-python-headless") or _pkg_version("opencv-python"),
        "cpu_model": _read_cpu_model(),
        "cpu_flags": flags,
        "cpu_flag_count": len(flags),
        "base_image": _read_base_image_info(),
        "env": {
            "OCR_CONF_THRESHOLD": os.getenv("OCR_CONF_THRESHOLD"),
            "OCR_MAX_CONCURRENCY": os.getenv("OCR_MAX_CONCURRENCY"),
            "OCR_IR_OPTIM": os.getenv("OCR_IR_OPTIM"),
            "OCR_ENABLE_MKLDNN": os.getenv("OCR_ENABLE_MKLDNN"),
            "OCR_CPU_THREADS": os.getenv("OCR_CPU_THREADS"),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Print OCR runtime diagnostics as JSON.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    args = parser.parse_args()
    payload = collect_runtime_diagnostics()
    if args.pretty:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(payload, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
