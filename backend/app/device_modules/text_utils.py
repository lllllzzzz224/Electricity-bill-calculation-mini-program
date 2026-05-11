from __future__ import annotations

import re
from typing import Dict, Iterable, List, Optional, Tuple

from ..ocr import TextLine
from .base import FieldCandidate


CONFUSABLE_TRANSLATION = str.maketrans(
    {
        "o": "0",
        "O": "0",
        "l": "1",
        "I": "1",
        "z": "2",
        "Z": "2",
        "s": "5",
        "S": "5",
        "b": "8",
        "B": "8",
        "t": "7",
        "T": "7",
        "j": "3",
        "J": "3",
    }
)


def normalize_text(text: str) -> str:
    norm = text.lower().strip()
    norm = norm.replace("\u3000", " ")
    norm = norm.replace("\uff1a", ":")
    norm = norm.replace("\uff08", "(").replace("\uff09", ")")
    norm = norm.replace("\uff0e", ".")
    norm = norm.replace("\u00b7", ".")
    norm = norm.replace("kw.h", "kwh").replace("kw-h", "kwh").replace("kw h", "kwh")
    norm = re.sub(r"\s+", " ", norm)
    return norm


def compact_text(text: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", normalize_text(text))


def has_any_keyword(text: str, keywords: Iterable[str]) -> bool:
    norm = normalize_text(text)
    for key in keywords:
        if normalize_text(key) in norm:
            return True
    return False


def extract_numbers(text: str) -> List[Tuple[float, str, str]]:
    results: List[Tuple[float, str, str]] = []
    for raw in re.findall(r"[0-9A-Za-z:\.]+", text):
        token = raw.translate(CONFUSABLE_TRANSLATION).replace(":", ".").strip(".")
        if not re.search(r"\d", token):
            continue
        candidates = [token]
        if re.search(r"[A-Za-z]", token):
            digits_only = re.sub(r"[^0-9.]", "", token).strip(".")
            if digits_only and digits_only != token:
                candidates.append(digits_only)
        seen: Dict[int, bool] = {}
        for parsed in candidates:
            if not parsed or parsed.count(".") > 1:
                continue
            try:
                value = float(parsed)
            except ValueError:
                continue
            if value <= 0 or value > 20000:
                continue
            key = int(round(value * 100))
            if key in seen:
                continue
            seen[key] = True
            results.append((value, raw, parsed))
    return results


def make_candidate(
    field: str,
    value: float,
    line: TextLine,
    line_index: int,
    *,
    score: float,
    label_similarity: float = 1.0,
    range_score: float = 1.0,
    unit_score: float = 1.0,
    layout_score: float = 1.0,
    template_score: float = 0.0,
    method: str = "label_rule",
) -> FieldCandidate:
    bounded = max(0.0, min(1.0, score))
    return FieldCandidate(
        field=field,
        value=value,
        score=round(bounded, 4),
        label_similarity=round(label_similarity, 4),
        range_score=round(range_score, 4),
        unit_score=round(unit_score, 4),
        layout_score=round(layout_score, 4),
        ocr_conf_score=round(max(0.0, min(1.0, line.confidence)), 4),
        source_text=line.text,
        source_index=line_index,
        template_score=round(template_score, 4),
        method=method,
    )


def find_best_number_in_line(
    line: TextLine,
    *,
    min_value: Optional[float] = None,
    max_value: Optional[float] = None,
) -> Optional[float]:
    numbers = [value for value, _, _ in extract_numbers(line.text)]
    if min_value is not None:
        numbers = [value for value in numbers if value >= min_value]
    if max_value is not None:
        numbers = [value for value in numbers if value <= max_value]
    if not numbers:
        return None
    return numbers[0]

