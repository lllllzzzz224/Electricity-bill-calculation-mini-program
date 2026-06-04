from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from .ocr import TextLine


@dataclass
class FieldCandidate:
    field: str
    value: float
    score: float
    label_similarity: float
    range_score: float
    unit_score: float
    layout_score: float
    ocr_conf_score: float
    source_text: str
    source_index: int
    template_score: float = 0.0
    method: str = "label_rule"


@dataclass
class NumberToken:
    value: float
    raw: str
    normalized: str
    scaled_from_int: bool = False


@dataclass
class NumberPoint:
    value: float
    line_index: int
    cx: float
    cy: float
    confidence: float
    source_text: str
    token_raw: str
    token_scaled: bool
    order: int = 0


FIELD_SPECS: Dict[str, Dict[str, object]] = {
    "input_power_w": {
        "aliases": [
            "\u8f93\u5165\u529f\u7387",
            "\u989d\u5b9a\u8f93\u5165\u529f\u7387",
            "\u529f\u7387",
            "\u4eba\u52a8\u7387",
            "\u4eba\u56fd\u7387",
            "\u5165\u56fd\u7387",
        ],
        "range": (300.0, 5000.0),
        "units": ["w", "\u74e6"],
    },
    "rated_input_power_w": {
        "aliases": [
            "\u989d\u5b9a\u8f93\u5165\u529f\u7387",
            "\u989d\u5b9a\u529f\u7387",
            "\u5b9a\u529f\u7387",
            "\u539f\u5b9a\u529f\u7387",
        ],
        "range": (300.0, 5000.0),
        "units": ["w", "\u74e6"],
    },
    "max_input_power_w": {
        "aliases": [
            "\u6700\u5927\u8f93\u5165\u529f\u7387",
            "\u6700\u5927\u529f\u7387",
            "\u5cf0\u503c\u529f\u7387",
        ],
        "range": (500.0, 7000.0),
        "units": ["w", "\u74e6"],
    },
    "cooling_capacity_w": {
        "aliases": [
            "\u5236\u51b7\u91cf",
            "\u989d\u5b9a\u5236\u51b7\u91cf",
            "\u51b7\u91cf",
            "\u539f\u5b9amb\u91cf",
        ],
        "range": (1500.0, 15000.0),
        "units": ["w", "\u74e6"],
    },
    "cooling_season_kwh": {
        "aliases": [
            "\u5236\u51b7\u5b63\u8282\u8017\u7535\u91cf",
            "\u51b7\u5b63\u8017\u7535\u91cf",
            "\u56fd\u51b7\u8282\u76f8\u7535\u91cf",
            "\u51b7\u8282\u76f8\u7535\u91cf",
            "\u5236\u51b7\u5b63\u8282\u7528\u7535",
        ],
        "range": (50.0, 5000.0),
        "units": ["kwh", "kw.h", "kw-h", "\u5ea6", "\u5343\u74e6\u65f6"],
    },
    "heating_season_kwh": {
        "aliases": [
            "\u5236\u70ed\u5b63\u8282\u8017\u7535\u91cf",
            "\u70ed\u5b63\u8017\u7535\u91cf",
            "\u5229\u70ed\u4e8b\u8282\u7528\u7535",
            "\u70ed\u5b63\u8282\u7528\u7535",
            "\u5236\u70ed\u5b63\u8282\u7528\u7535",
        ],
        "range": (50.0, 5000.0),
        "units": ["kwh", "kw.h", "kw-h", "\u5ea6", "\u5343\u74e6\u65f6"],
    },
    "eer_or_apf": {
        "aliases": ["\u80fd\u6548\u6bd4", "apf", "eer", "\u81ea\u6548\u6bd4"],
        "range": (1.0, 8.0),
        "units": ["", "w/w"],
    },
}


SEASON_ANCHORS = [
    "\u5b63\u8282",
    "\u8017\u7535\u91cf",
    "\u51b7\u8282\u76f8\u7535\u91cf",
    "\u56fd\u51b7\u8282\u76f8\u7535\u91cf",
    "apf",
    "kwh",
]

FIXED_ANCHORS = [
    "\u80fd\u6548\u6bd4",
    "eer",
    "\u8f93\u5165\u529f\u7387",
    "\u5236\u51b7\u91cf",
]

NON_AC_ANCHORS = [
    "gb120212",
    "\u5c0f\u65f6",
    "24h",
    "24\u5c0f\u65f6",
]


def _normalize_text(text: str) -> str:
    t = text.lower().strip()
    t = t.replace("\u3000", " ")
    t = t.replace("\uff1a", ":")
    t = t.replace("\uff08", "(").replace("\uff09", ")")
    t = t.replace("\uff0e", ".")
    t = t.replace("\u00b7", ".")
    t = t.replace("kw.h", "kwh").replace("kw-h", "kwh").replace("kw h", "kwh")
    t = t.replace("k w h", "kwh")
    t = t.replace("\u81ea\u6548\u6bd4", "\u80fd\u6548\u6bd4")
    t = t.replace("\u4eba\u52a8\u7387", "\u8f93\u5165\u529f\u7387")
    t = t.replace("\u4eba\u56fd\u7387", "\u8f93\u5165\u529f\u7387")
    t = t.replace("\u5165\u56fd\u7387", "\u8f93\u5165\u529f\u7387")
    t = t.replace("\u56fd\u51b7\u8282\u76f8\u7535\u91cf", "\u5236\u51b7\u5b63\u8282\u8017\u7535\u91cf")
    t = t.replace("\u51b7\u8282\u76f8\u7535\u91cf", "\u5236\u51b7\u5b63\u8282\u8017\u7535\u91cf")
    t = t.replace("gd120313", "gb120213")
    t = re.sub(r"\s+", " ", t)
    return t


def _compact(text: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", text.lower())


def _extract_numbers(text: str) -> List[NumberToken]:
    confusable = str.maketrans(
        {
            "o": "0",
            "O": "0",
            "l": "1",
            "I": "1",
            "j": "3",
            "J": "3",
            "t": "7",
            "T": "7",
            "z": "2",
            "Z": "2",
            "s": "5",
            "S": "5",
            "b": "8",
            "B": "8",
        }
    )
    tokens: List[NumberToken] = []
    for raw in re.findall(r"[0-9A-Za-z:\.]+", text):
        normalized = raw.translate(confusable)
        if not re.search(r"\d", normalized):
            continue
        primary = normalized.replace(":", ".").strip(".")
        parse_tokens = [primary]
        if re.search(r"[A-Za-z]", primary):
            # OCR often mixes letters inside numeric blobs (e.g. J70N0 -> 3700).
            compact_digits = re.sub(r"[^0-9.]", "", primary).strip(".")
            if compact_digits and compact_digits != primary:
                parse_tokens.append(compact_digits)

        seen_local: Dict[int, bool] = {}
        for parsed in parse_tokens:
            if not parsed or parsed.count(".") > 1:
                continue
            if re.fullmatch(r"\d{6,}", parsed):
                continue
            try:
                value = float(parsed)
            except ValueError:
                continue
            if value <= 0 or value > 20000:
                continue
            key_local = round(value * 100)
            if key_local in seen_local:
                continue
            seen_local[key_local] = True
            tokens.append(NumberToken(value=value, raw=raw, normalized=parsed))

            digits = re.sub(r"\D", "", parsed)
            if "." not in parsed and len(digits) == 3:
                scaled = int(digits) / 100.0
                if 1.0 <= scaled <= 8.0:
                    tokens.append(
                        NumberToken(
                            value=scaled,
                            raw=raw,
                            normalized=f"{scaled:.2f}",
                            scaled_from_int=True,
                        )
                    )

    dedup: Dict[Tuple[int, int], NumberToken] = {}
    for t in tokens:
        key = (round(t.value * 100), int(t.scaled_from_int))
        dedup[key] = t
    return list(dedup.values())


def _label_similarity(line_text: str, aliases: List[str]) -> float:
    best = 0.0
    for alias in aliases:
        alias_n = _normalize_text(alias)
        if alias_n in line_text:
            return 1.0
        best = max(best, SequenceMatcher(None, alias_n, line_text).ratio())
    return best


def _unit_score(line_text: str, units: List[str]) -> float:
    if not units:
        return 0.5
    line = _normalize_text(line_text)
    for unit in units:
        u = _normalize_text(unit)
        if not u:
            continue
        if u in line:
            return 1.0
    if "w" in units and re.search(r"\b\d+\s*w\b", line):
        return 1.0
    if "kwh" in units and "kwh" in line:
        return 1.0
    return 0.25


def _range_score(value: float, vmin: float, vmax: float) -> float:
    if vmin <= value <= vmax:
        return 1.0
    pad = (vmax - vmin) * 0.2
    if (vmin - pad) <= value <= (vmax + pad):
        return 0.4
    return 0.0


def _layout_score(anchor: TextLine, value_line: TextLine) -> float:
    dy = abs(anchor.cy - value_line.cy)
    dx = abs(anchor.cx - value_line.cx)
    if dy <= max(anchor.h, value_line.h) * 0.8:
        if value_line.cx >= anchor.cx or dx <= anchor.h * 8:
            return 1.0
    if dy <= max(anchor.h, value_line.h) * 2.2:
        return 0.75
    if dy <= max(anchor.h, value_line.h) * 3.5:
        return 0.5
    return 0.25


def _compose_score(
    label_similarity: float,
    range_score: float,
    unit_score: float,
    layout_score: float,
    ocr_conf_score: float,
    template_score: float,
) -> float:
    score = (
        label_similarity * 0.30
        + range_score * 0.25
        + unit_score * 0.12
        + layout_score * 0.12
        + ocr_conf_score * 0.06
        + template_score * 0.15
    )
    return max(0.0, min(1.0, round(score, 4)))


def _candidate_from_number(
    field: str,
    value: float,
    spec: Dict[str, object],
    source_line: TextLine,
    source_index: int,
    label_similarity: float,
    layout_score: float,
    template_score: float,
    method: str,
) -> Optional[FieldCandidate]:
    vmin, vmax = spec["range"]  # type: ignore[index]
    r_score = _range_score(value, float(vmin), float(vmax))
    if r_score <= 0.0:
        return None
    units = spec["units"]  # type: ignore[index]
    u_score = _unit_score(source_line.text, units)
    c_score = max(0.0, min(1.0, source_line.confidence))
    score = _compose_score(label_similarity, r_score, u_score, layout_score, c_score, template_score)
    return FieldCandidate(
        field=field,
        value=value,
        score=score,
        label_similarity=round(label_similarity, 4),
        range_score=round(r_score, 4),
        unit_score=round(u_score, 4),
        layout_score=round(layout_score, 4),
        ocr_conf_score=round(c_score, 4),
        source_text=source_line.text,
        source_index=source_index,
        template_score=round(template_score, 4),
        method=method,
    )


def _extract_numeric_stack(lines: List[TextLine]) -> List[NumberPoint]:
    stack: List[NumberPoint] = []
    for idx, line in enumerate(lines):
        nums = _extract_numbers(line.text)
        for tok in nums:
            stack.append(
                NumberPoint(
                    value=tok.value,
                    line_index=idx,
                    cx=line.cx,
                    cy=line.cy,
                    confidence=line.confidence,
                    source_text=line.text,
                    token_raw=tok.raw,
                    token_scaled=tok.scaled_from_int,
                )
            )

    stack.sort(key=lambda x: (x.cy, x.cx))
    dedup: List[NumberPoint] = []
    for p in stack:
        if dedup:
            last = dedup[-1]
            close_val = abs(last.value - p.value) <= 0.01
            close_pos = abs(last.cy - p.cy) <= 2 and abs(last.cx - p.cx) <= 2
            if close_val and close_pos:
                continue
        dedup.append(p)
    for i, p in enumerate(dedup):
        p.order = i
    return dedup


def _template_context(lines: List[TextLine]) -> Dict[str, object]:
    norm_lines = [_normalize_text(x.text) for x in lines]
    merged = " ".join(norm_lines)
    compact = _compact(merged)

    fixed_hits = 0
    inverter_hits = 0
    non_ac_hits = 0

    for a in FIXED_ANCHORS:
        if _normalize_text(a) in merged:
            fixed_hits += 1
    for a in SEASON_ANCHORS:
        if _normalize_text(a) in merged:
            inverter_hits += 1
    for a in NON_AC_ANCHORS:
        if _normalize_text(a) in merged or _normalize_text(a) in compact:
            non_ac_hits += 1

    has_gb120213 = ("gb120213" in compact) or ("120213" in compact) or bool(re.search(r"21\D*3\D*2010", merged))
    has_gb12013_weak = bool(re.search(r"120\D*1?3\D*2?0?1?0", merged))
    has_gb21455 = ("gb21455" in compact) or ("21455" in compact)
    if has_gb120213:
        fixed_hits += 2
    elif has_gb12013_weak and fixed_hits > 0:
        fixed_hits += 1
    if has_gb21455:
        inverter_hits += 2

    numbers = _extract_numeric_stack(lines)
    decimals = [x for x in numbers if 1.0 <= x.value <= 8.0]
    medium_ints = [x for x in numbers if 300.0 <= x.value <= 5000.0]
    large_ints = [x for x in numbers if 1500.0 <= x.value <= 15000.0]
    season_ints = [x for x in numbers if 50.0 <= x.value <= 5000.0]
    season_like = [x for x in numbers if 180.0 <= x.value <= 900.0]
    capacity_like = [x for x in numbers if 1500.0 <= x.value <= 5000.0]

    fixed_score = 0.0
    inverter_score = 0.0
    non_ac_score = 0.0
    fixed_score += min(0.5, fixed_hits * 0.12)
    inverter_score += min(0.5, inverter_hits * 0.12)
    non_ac_score += min(0.5, non_ac_hits * 0.18)

    if decimals and len(medium_ints) >= 1 and len(large_ints) >= 1:
        fixed_score += 0.35
    if decimals and len([x for x in medium_ints if x.value >= 500.0]) >= 2:
        fixed_score += 0.15
    if has_gb120213 and decimals:
        fixed_score += 0.08
    if len(season_ints) >= 4:
        inverter_score += 0.20
    if decimals:
        inverter_score += 0.10
    if decimals and season_like and capacity_like:
        inverter_score += 0.32

    if "kwh24h" in compact or "24h" in compact:
        non_ac_score += 0.35

    template_type = "unknown"
    template_score = 0.0
    if non_ac_score >= 0.55:
        template_type = "non_ac"
        template_score = min(1.0, non_ac_score)
    elif fixed_score >= inverter_score and fixed_score >= 0.45:
        template_type = "fixed_gb12021_3"
        template_score = min(1.0, fixed_score)
    elif inverter_score >= 0.45:
        template_type = "inverter_gb21455"
        template_score = min(1.0, inverter_score)

    return {
        "template_type": template_type,
        "template_score": round(template_score, 4),
        "fixed_score": round(min(1.0, fixed_score), 4),
        "inverter_score": round(min(1.0, inverter_score), 4),
        "non_ac_score": round(min(1.0, non_ac_score), 4),
        "has_gb120213": has_gb120213,
        "has_gb12013_weak": has_gb12013_weak,
        "has_gb21455": has_gb21455,
    }


def _label_based_candidates(lines: List[TextLine]) -> List[FieldCandidate]:
    candidates: List[FieldCandidate] = []
    norm_lines = [_normalize_text(x.text) for x in lines]
    for idx, line in enumerate(lines):
        line_text = norm_lines[idx]
        for field, spec in FIELD_SPECS.items():
            aliases = spec["aliases"]  # type: ignore[index]
            label_sim = _label_similarity(line_text, aliases)
            if label_sim < 0.28:
                continue
            for src_idx in range(max(0, idx - 4), min(len(lines), idx + 5)):
                src = lines[src_idx]
                src_norm = norm_lines[src_idx]
                nums = _extract_numbers(src_norm)
                if not nums:
                    continue
                for num in nums:
                    if field in ("cooling_season_kwh", "heating_season_kwh") and num.value > 1800:
                        continue
                    cand = _candidate_from_number(
                        field=field,
                        value=num.value,
                        spec=spec,  # type: ignore[arg-type]
                        source_line=src,
                        source_index=src_idx,
                        label_similarity=label_sim,
                        layout_score=_layout_score(line, src),
                        template_score=0.0,
                        method="label_rule",
                    )
                    if cand is not None:
                        candidates.append(cand)
    return candidates


def _make_template_candidate(
    field: str,
    value: float,
    spec: Dict[str, object],
    point: NumberPoint,
    template_score: float,
    label_floor: float,
    method: str,
) -> Optional[FieldCandidate]:
    pseudo_line = TextLine(
        text=point.source_text,
        confidence=point.confidence,
        x0=point.cx,
        y0=point.cy,
        x1=point.cx + 1.0,
        y1=point.cy + 1.0,
        cx=point.cx,
        cy=point.cy,
        h=16.0,
    )
    cand = _candidate_from_number(
        field=field,
        value=value,
        spec=spec,
        source_line=pseudo_line,
        source_index=point.line_index,
        label_similarity=max(label_floor, template_score * 0.72),
        layout_score=0.92,
        template_score=template_score,
        method=method,
    )
    return cand


def _fixed_template_candidates(lines: List[TextLine], template_score: float) -> List[FieldCandidate]:
    cands: List[FieldCandidate] = []
    stack = _extract_numeric_stack(lines)
    def _decimal_priority(point: NumberPoint) -> float:
        src_norm = _normalize_text(point.source_text)
        score = 0.0
        if "." in point.token_raw or ":" in point.token_raw or point.token_scaled:
            score += 2.0
        if 2.2 <= point.value <= 5.8:
            score += 1.4
        if any(k in src_norm for k in ("\u80fd\u6548", "apf", "eer", "\u6548\u6bd4")):
            score += 2.0
        if "kf-" in src_norm or "kfr" in src_norm:
            score -= 1.2
        if "\u5143" in src_norm:
            score -= 1.0
        return score

    decimals = [x for x in stack if 2.0 <= x.value <= 8.0]
    decimals = sorted(decimals, key=lambda x: (-_decimal_priority(x), x.order))
    power_values = [x for x in stack if 200.0 <= x.value <= 5000.0]
    cooling_values = [x for x in stack if 1500.0 <= x.value <= 15000.0]
    if not decimals or not cooling_values:
        return cands

    eer = decimals[0]
    power: Optional[NumberPoint] = None
    cooling: Optional[NumberPoint] = None

    ordered_after = [x for x in power_values if x.order > eer.order and x.value >= 500.0]
    if len(ordered_after) >= 2:
        n1, n2 = ordered_after[0], ordered_after[1]
        if n1.value <= n2.value:
            power, cooling = n1, n2
        else:
            power, cooling = n2, n1
    else:
        next_power = next((x for x in power_values if x.order > eer.order), None)
        next_cooling = next((x for x in cooling_values if x.order > (next_power.order if next_power else eer.order)), None)
        power = next_power
        cooling = next_cooling

    if cooling is None:
        cooling = next((x for x in cooling_values if x.order > eer.order), cooling_values[0])
    if power is None:
        power = next((x for x in power_values if x.order > eer.order), None)

    if power is not None and cooling is not None and power.order == cooling.order:
        power = None
    if power is not None and power.value < 300 and cooling is not None:
        power = None

    spec_eer = FIELD_SPECS["eer_or_apf"]
    spec_power = FIELD_SPECS["input_power_w"]
    spec_rated = FIELD_SPECS["rated_input_power_w"]
    spec_cooling = FIELD_SPECS["cooling_capacity_w"]

    eer_cand = _make_template_candidate(
        field="eer_or_apf",
        value=eer.value,
        spec=spec_eer,  # type: ignore[arg-type]
        point=eer,
        template_score=template_score,
        label_floor=0.72,
        method="template_fixed_stack",
    )
    if eer_cand is not None:
        cands.append(eer_cand)

    if cooling is not None:
        cool_cand = _make_template_candidate(
            field="cooling_capacity_w",
            value=cooling.value,
            spec=spec_cooling,  # type: ignore[arg-type]
            point=cooling,
            template_score=template_score,
            label_floor=0.64,
            method="template_fixed_stack",
        )
        if cool_cand is not None:
            cands.append(cool_cand)

    if power is not None:
        power_cand = _make_template_candidate(
            field="input_power_w",
            value=power.value,
            spec=spec_power,  # type: ignore[arg-type]
            point=power,
            template_score=template_score,
            label_floor=0.62,
            method="template_fixed_stack",
        )
        if power_cand is not None:
            cands.append(power_cand)
        rated_cand = _make_template_candidate(
            field="rated_input_power_w",
            value=power.value,
            spec=spec_rated,  # type: ignore[arg-type]
            point=power,
            template_score=template_score,
            label_floor=0.6,
            method="template_fixed_stack",
        )
        if rated_cand is not None:
            cands.append(rated_cand)

    if cooling is not None and (power is None) and eer.value > 0:
        derived_power = round((cooling.value / eer.value) / 10.0) * 10.0
        if 300.0 <= derived_power <= 5000.0:
            derived_point = NumberPoint(
                value=derived_power,
                line_index=cooling.line_index,
                cx=cooling.cx,
                cy=cooling.cy,
                confidence=min(eer.confidence, cooling.confidence),
                source_text=f"{cooling.source_text} | derived {cooling.value:.0f}/{eer.value:.2f}",
                token_raw="derived",
                token_scaled=False,
                order=cooling.order,
            )
            power_cand = _make_template_candidate(
                field="input_power_w",
                value=derived_power,
                spec=spec_power,  # type: ignore[arg-type]
                point=derived_point,
                template_score=min(1.0, template_score * 0.92),
                label_floor=0.6,
                method="template_fixed_derived",
            )
            if power_cand is not None:
                cands.append(power_cand)
            rated_cand = _make_template_candidate(
                field="rated_input_power_w",
                value=derived_power,
                spec=spec_rated,  # type: ignore[arg-type]
                point=derived_point,
                template_score=min(1.0, template_score * 0.92),
                label_floor=0.58,
                method="template_fixed_derived",
            )
            if rated_cand is not None:
                cands.append(rated_cand)

    return cands


def _inverter_template_candidates(lines: List[TextLine], template_score: float) -> List[FieldCandidate]:
    cands: List[FieldCandidate] = []
    stack = _extract_numeric_stack(lines)
    if len(stack) < 3:
        return cands

    def _looks_like_standard_line(text: str) -> bool:
        t = _normalize_text(text)
        return ("gb" in t) or ("\u6807\u51c6" in t)

    def _apf_priority(point: NumberPoint) -> float:
        src_norm = _normalize_text(point.source_text)
        score = 0.0
        if "." in point.token_raw or ":" in point.token_raw or point.token_scaled:
            score += 2.0
        if 2.5 <= point.value <= 5.8:
            score += 1.5
        if any(k in src_norm for k in ("apf", "eer", "\u80fd\u6548", "\u6548\u6bd4")):
            score += 1.8
        if "\u5143" in src_norm:
            score -= 1.0
        return score

    apf_pool = [x for x in stack if 2.0 <= x.value <= 8.0]
    apf_pool = sorted(apf_pool, key=lambda x: (-_apf_priority(x), x.order))
    apf = apf_pool[0] if apf_pool else None
    capacities = [x for x in stack if 1500.0 <= x.value <= 15000.0 and not _looks_like_standard_line(x.source_text)]

    if apf is not None:
        apf_cand = _make_template_candidate(
            field="eer_or_apf",
            value=apf.value,
            spec=FIELD_SPECS["eer_or_apf"],  # type: ignore[arg-type]
            point=apf,
            template_score=template_score,
            label_floor=0.68,
            method="template_inverter_stack",
        )
        if apf_cand is not None:
            cands.append(apf_cand)

    cooling_cap: Optional[NumberPoint] = capacities[0] if capacities else None
    heating_cap: Optional[NumberPoint] = capacities[1] if len(capacities) > 1 else None

    if cooling_cap is not None:
        cool_cap_cand = _make_template_candidate(
            field="cooling_capacity_w",
            value=cooling_cap.value,
            spec=FIELD_SPECS["cooling_capacity_w"],  # type: ignore[arg-type]
            point=cooling_cap,
            template_score=template_score,
            label_floor=0.62,
            method="template_inverter_stack",
        )
        if cool_cap_cand is not None:
            cands.append(cool_cap_cand)

    used_orders = {x.order for x in [apf, cooling_cap, heating_cap] if x is not None}
    min_order = max([x.order for x in [cooling_cap, heating_cap, apf] if x is not None], default=-1)
    season_values = [
        x
        for x in stack
        if 50.0 <= x.value <= 5000.0
        and x.order not in used_orders
        and x.order > min_order
        and not _looks_like_standard_line(x.source_text)
    ]

    # Recover dropped leading digit for tiny seasonal numbers like "07" -> 407.
    recovered_season: List[NumberPoint] = []
    if apf is not None and cooling_cap is not None and 2.5 <= apf.value <= 6.0 and cooling_cap.value >= 1800:
        for x in stack:
            if x.order <= min_order or x.order in used_orders:
                continue
            if _looks_like_standard_line(x.source_text):
                continue
            if x.value > 0 and x.value < 50:
                digit_str = re.sub(r"\D", "", x.token_raw)
                if digit_str and len(digit_str) <= 2:
                    fixed = x.value + 400.0
                    if 120.0 <= fixed <= 900.0:
                        recovered_season.append(
                            NumberPoint(
                                value=fixed,
                                line_index=x.line_index,
                                cx=x.cx,
                                cy=x.cy,
                                confidence=max(0.45, x.confidence * 0.9),
                                source_text=f"{x.source_text} | recovered+400",
                                token_raw=f"{x.token_raw}+400",
                                token_scaled=False,
                                order=x.order,
                            )
                        )
    season_values.extend(recovered_season)

    if not season_values:
        season_values = [x for x in stack if 80.0 <= x.value <= 5000.0][-2:]

    season_values = sorted(season_values, key=lambda x: (x.cy, x.cx))
    cooling_season = season_values[0] if season_values else None
    heating_season = season_values[1] if len(season_values) > 1 else None

    if cooling_season is not None:
        cool_s_cand = _make_template_candidate(
            field="cooling_season_kwh",
            value=cooling_season.value,
            spec=FIELD_SPECS["cooling_season_kwh"],  # type: ignore[arg-type]
            point=cooling_season,
            template_score=template_score,
            label_floor=0.66,
            method="template_inverter_stack",
        )
        if cool_s_cand is not None:
            cands.append(cool_s_cand)

    if heating_season is not None:
        heat_s_cand = _make_template_candidate(
            field="heating_season_kwh",
            value=heating_season.value,
            spec=FIELD_SPECS["heating_season_kwh"],  # type: ignore[arg-type]
            point=heating_season,
            template_score=template_score,
            label_floor=0.64,
            method="template_inverter_stack",
        )
        if heat_s_cand is not None:
            cands.append(heat_s_cand)

    return cands


def _dedup_candidates(candidates: List[FieldCandidate]) -> List[FieldCandidate]:
    dedup: Dict[Tuple[str, int, int], FieldCandidate] = {}
    for c in candidates:
        key = (c.field, c.source_index, int(round(c.value * 10)))
        if key not in dedup or c.score > dedup[key].score:
            dedup[key] = c
    return sorted(dedup.values(), key=lambda x: x.score, reverse=True)


def build_field_candidates(lines: List[TextLine], context: Optional[Dict[str, object]] = None) -> List[FieldCandidate]:
    template = _template_context(lines)
    label_candidates = _label_based_candidates(lines)
    template_candidates: List[FieldCandidate] = []

    t_type = str(template.get("template_type", "unknown"))
    t_score = float(template.get("template_score", 0.0))
    if t_type == "fixed_gb12021_3":
        template_candidates = _fixed_template_candidates(lines, t_score)
    elif t_type == "inverter_gb21455":
        template_candidates = _inverter_template_candidates(lines, t_score)

    merged = _dedup_candidates(label_candidates + template_candidates)
    if context is not None:
        context.update(template)
        context["label_candidate_count"] = len(label_candidates)
        context["template_candidate_count"] = len(template_candidates)
        context["candidate_count"] = len(merged)
    return merged


def pick_best_candidates(candidates: List[FieldCandidate], min_score: float = 0.55) -> Dict[str, FieldCandidate]:
    best: Dict[str, FieldCandidate] = {}
    for c in candidates:
        if c.score < min_score:
            continue
        if c.field not in best or c.score > best[c.field].score:
            best[c.field] = c
    return best
