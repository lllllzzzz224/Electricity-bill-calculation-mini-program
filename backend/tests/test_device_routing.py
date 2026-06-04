from __future__ import annotations

from typing import List

import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.ocr import TextLine


def _line(text: str, idx: int, conf: float = 0.95) -> TextLine:
    y0 = float(idx * 24)
    y1 = y0 + 18.0
    return TextLine(
        text=text,
        confidence=conf,
        x0=0.0,
        y0=y0,
        x1=320.0,
        y1=y1,
        cx=160.0,
        cy=(y0 + y1) / 2.0,
        h=18.0,
    )


def _trace_line(text: str, conf: float, x1: float, y1: float, x2: float, y2: float) -> TextLine:
    return TextLine(
        text=text,
        confidence=conf,
        x0=x1,
        y0=y1,
        x1=x2,
        y1=y2,
        cx=(x1 + x2) / 2.0,
        cy=(y1 + y2) / 2.0,
        h=max(1.0, y2 - y1),
    )


def _mock_ocr_pipeline(monkeypatch: pytest.MonkeyPatch, lines: List[TextLine]) -> None:
    dummy = np.zeros((64, 64, 3), dtype=np.uint8)
    monkeypatch.setattr(main, "decode_image_bytes", lambda raw: dummy)
    monkeypatch.setattr(
        main,
        "choose_ocr_branch",
        lambda img: (
            dummy,
            "original",
            {"area_ratio": 0.25, "skew_score": 0.0, "small_label_mode": False},
        ),
    )
    monkeypatch.setattr(main, "preprocess_image", lambda image, roi, upsample_small=False: image)
    monkeypatch.setattr(main, "preprocess_small_label_image", lambda image, roi: image)
    monkeypatch.setattr(main, "run_ocr", lambda image: lines)


@pytest.fixture
def client() -> TestClient:
    main.RESULT_STORE.clear()
    return TestClient(main.app)


def _estimate(client: TestClient, image_bytes: bytes = b"mock", **data):
    payload = {
        "hours_per_day": "8",
        "days": "30",
        "landlord_rate_yuan_per_kwh": "1.5",
        **{k: str(v) for k, v in data.items()},
    }
    return client.post(
        "/api/v1/prototype/estimate",
        data=payload,
        files={"image": ("mock.jpg", image_bytes, "image/jpeg")},
    )


def _assert_timing_ms(observability: dict) -> None:
    timing = observability.get("timing_ms")
    assert isinstance(timing, dict)
    for key in [
        "request_read_ms",
        "upload_ms",
        "preprocess_ms",
        "ocr_ms",
        "parse_ms",
        "billing_ms",
        "total_ms",
    ]:
        assert key in timing
        assert isinstance(timing[key], (int, float))
        assert timing[key] >= 0


def test_health_startup_only_mode(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["check_mode"] == "startup_only"
    assert "deep_health" not in body


def test_health_deep_mode(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        main,
        "_run_deep_health_probe",
        lambda: {"pass": True, "status": "ok", "returncode": 0, "elapsed_ms": 1.0},
    )
    res = client.get("/api/v1/health", params={"deep": "true"})
    body = res.json()
    assert res.status_code == 200
    assert body["check_mode"] == "deep"
    assert body["ocr_ready"] is True
    assert body["deep_health"]["status"] == "ok"


def test_invalid_device_type(client: TestClient) -> None:
    res = _estimate(client, device_type="UNKNOWN_DEVICE")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is False
    assert body["error_code"] == "INVALID_DEVICE_TYPE"


def test_image_too_large(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "MAX_IMAGE_BYTES", 4)
    res = _estimate(client, image_bytes=b"0123456789", device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is False
    assert body["error_code"] == "IMAGE_TOO_LARGE"


def test_washing_machine_needs_cycles_input(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u8017\u7535\u91cf 0.85 kWh/cycle", 0, 0.93),
        _line("\u6d17\u8863\u673a", 1, 0.99),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="WASHING_MACHINE")
    body = res.json()
    assert body["success"] is False
    assert body["algorithm_path"] == "washing_kwh_per_cycle"
    assert body["error_code"] == "NEEDS_USER_INPUT"
    assert body["needs_user_input"]["field"] == "cycles"
    assert body["diagnosis_mode"] == "needs_user_input"
    assert "manual_cycles" in body["recommended_next_input"]
    assert body["result_state"] == "needs_user_input"
    assert body["save_allowed"] is False
    assert body["next_input_codes"] == body["recommended_next_input"]
    assert "请补充本月使用次数" in body["next_input_labels"]


def test_non_washing_empty_cycles_treated_as_none(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u4e2d\u56fd\u80fd\u6548\u6807\u8bc6", 0, 0.99),
        _line("\u7efc\u5408\u8017\u7535\u91cf(\u5343\u74e6\u65f6/24\u5c0f\u65f6) 1.08", 1, 0.96),
        _line("GB12021.2-2015", 2, 0.96),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR", cycles="")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["error_code"] is None
    assert body["algorithm_path"] == "fridge_daily_kwh_24h"
    assert body["result_state"] == "usable"
    assert body["save_allowed"] is True
    assert body["user_status_title"] == "结果可用"
    _assert_timing_ms(body["observability"])


def test_washing_machine_empty_cycles_with_cycles_mode_returns_needs_user_input(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [
        _line("\u8017\u7535\u91cf 0.85 kWh/cycle", 0, 0.93),
        _line("\u6d17\u8863\u673a", 1, 0.99),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="WASHING_MACHINE", usage_mode="cycles", cycles="")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is False
    assert body["error_code"] == "NEEDS_USER_INPUT"
    assert body["needs_user_input"]["field"] == "cycles"


def test_washing_machine_invalid_cycles_text_returns_invalid_usage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    lines = [
        _line("\u8017\u7535\u91cf 0.85 kWh/cycle", 0, 0.93),
        _line("\u6d17\u8863\u673a", 1, 0.99),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="WASHING_MACHINE", usage_mode="cycles", cycles="abc")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is False
    assert body["error_code"] == "INVALID_USAGE_INPUT"


def test_washing_machine_valid_cycles_calculates_energy(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u8017\u7535\u91cf 0.85 kWh/cycle", 0, 0.93),
        _line("\u6d17\u8863\u673a", 1, 0.99),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="WASHING_MACHINE", usage_mode="cycles", cycles=12)
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["algorithm_path"] == "washing_kwh_per_cycle"
    assert body["energy"]["default_kwh"] == 10.2


def test_ocr_runtime_error(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    dummy = np.zeros((64, 64, 3), dtype=np.uint8)
    monkeypatch.setattr(main, "decode_image_bytes", lambda raw: dummy)
    monkeypatch.setattr(main, "choose_ocr_branch", lambda img: (dummy, "original", {"small_label_mode": False}))
    monkeypatch.setattr(main, "preprocess_image", lambda image, roi, upsample_small=False: image)
    monkeypatch.setattr(main, "preprocess_small_label_image", lambda image, roi: image)

    def _boom(_: object):
        raise RuntimeError("mock ocr failure")

    monkeypatch.setattr(main, "run_ocr", _boom)
    res = _estimate(client, device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    assert body["success"] is False
    assert body["error_code"] == "OCR_RUNTIME_ERROR"
    assert body["fallback_required"] is True


def test_device_mismatch_warning(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u4e2d\u56fd\u80fd\u6548\u6807\u8bc6", 0, 0.99),
        _line("\u5236\u51b7\u5b63\u8282\u8017\u7535\u91cf(kWh) 762", 1, 0.95),
        _line("\u8f93\u5165\u529f\u7387(W) 1060", 2, 0.94),
        _line("\u5236\u51b7\u91cf(W) 3500", 3, 0.94),
        _line("\u4f9d\u636e\u56fd\u5bb6\u6807\u51c6 GB21455-2019", 4, 0.93),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR")
    body = res.json()
    assert body["success"] is True
    assert body["detected_device_type"] == "AIR_CONDITIONER_INVERTER"
    assert body["device_mismatch_warning"] is not None
    assert body["error_code"] == "DEVICE_MISMATCH"
    assert body["algorithm_path"] == "algorithm1"
    assert body["diagnosis_mode"] == "needs_review"
    assert "confirm_device_type" in body["recommended_next_input"]


def test_refrigerator_not_affected_by_hours(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u4e2d\u56fd\u80fd\u6548\u6807\u8bc6", 0, 0.99),
        _line("\u7efc\u5408\u8017\u7535\u91cf(\u5343\u74e6\u65f6/24\u5c0f\u65f6) 0.58", 1, 0.96),
        _line("\u4f9d\u636e\u56fd\u5bb6\u6807\u51c6 GB12021.2-2015", 2, 0.96),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    r1 = _estimate(client, device_type="REFRIGERATOR", hours_per_day=1, days=30)
    r2 = _estimate(client, device_type="REFRIGERATOR", hours_per_day=20, days=30)
    b1 = r1.json()
    b2 = r2.json()
    assert b1["success"] is True
    assert b2["success"] is True
    assert b1["algorithm_path"] == b2["algorithm_path"] == "fridge_daily_kwh_24h"
    assert b1["energy"]["default_kwh"] == b2["energy"]["default_kwh"] == 17.4
    _assert_timing_ms(b1["observability"])
    _assert_timing_ms(b2["observability"])


def test_refrigerator_failure_has_timing_ms(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("中国能效标识", 0, 0.99),
        _line("冷藏室容积(升) 376", 1, 0.96),
        _line("冷冻室容积(升) 205", 2, 0.96),
        _line("GB12021.2-2015", 3, 0.96),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is False
    assert body["fallback_required"] is True
    assert body["result_state"] == "fallback_required"
    assert body["save_allowed"] is False
    _assert_timing_ms(body["observability"])


def test_low_confidence_sample_returns_needs_review_mode(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u4e2d\u56fd\u80fd\u6548\u6807\u8bc6", 0, 0.95),
        _line("\u7efc\u5408\u8017\u7535\u91cf(\u5343\u74e6\u65f6/24\u5c0f\u65f6) 1.08", 1, 0.20),
        _line("GB12021.2-2015", 2, 0.95),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR", days=30)
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["fallback_required"] is True
    assert body["diagnosis_mode"] == "needs_review"
    assert "retake_photo" in body["recommended_next_input"]
    assert body["result_state"] == "usable_with_review"
    assert body["save_allowed"] is True
    assert "建议补拍一张更清晰的铭牌照片" in body["next_input_labels"]


def test_air_conditioner_algorithm_not_regressed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u4e2d\u56fd\u80fd\u6548\u6807\u8bc6", 0, 0.99),
        _line("\u5236\u51b7\u5b63\u8282\u8017\u7535\u91cf(kWh) 762", 1, 0.95),
        _line("\u8f93\u5165\u529f\u7387(W) 1060", 2, 0.94),
        _line("\u5236\u51b7\u91cf(W) 3500", 3, 0.94),
        _line("\u4f9d\u636e\u56fd\u5bb6\u6807\u51c6 GB21455-2019", 4, 0.93),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    assert body["success"] is True
    assert body["algorithm_path"] == "algorithm1"
    assert body["source"] == "season_kwh_1136"
    assert body["detected_device_type"] == "AIR_CONDITIONER_INVERTER"
    assert body["error_code"] is None
    assert body["diagnosis_mode"] == "confident"
    _assert_timing_ms(body["observability"])


def test_ac_algorithm2_191158_rejects_2600_as_input(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _trace_line("贝的型导", 0.5375, 28.0, 63.0, 155.0, 103.0),
        _trace_line("能低 尔", 0.8032, 3.0, 153.0, 578.0, 189.0),
        _trace_line("2", 0.9992, 260.0, 181.0, 299.0, 220.0),
        _trace_line("3", 0.9973, 308.0, 237.0, 348.0, 273.0),
        _trace_line("3.47", 0.9992, 484.0, 346.0, 588.0, 394.0),
        _trace_line("能效比 750", 0.9939, 19.0, 403.0, 594.0, 471.0),
        _trace_line("榆人功率（W） 2600", 0.9066, 18.0, 476.0, 596.0, 537.0),
        _trace_line("制羚（W）", 0.7417, 19.0, 534.0, 250.0, 594.0),
        _trace_line("密据国家楼准：GB12021.3-2010", 0.8884, 68.0, 615.0, 527.0, 701.0),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    obs = body["observability"]

    assert "input_binding_risk_flags" in obs
    assert "excluded_input_candidates" in obs
    assert "input_equals_cooling_capacity" in obs["input_binding_risk_flags"]
    assert any(abs(float(x["value"]) - 2600.0) < 1e-6 for x in obs["excluded_input_candidates"])

    if body["success"]:
        assert body["algorithm_path"] == "algorithm2"
        assert body["power_w"] == pytest.approx(323.44, abs=0.3)
    else:
        assert body["error_code"] == "NEEDS_USER_INPUT"
    assert body.get("power_w") != pytest.approx(1121.25, abs=0.01)


def test_ac_algorithm2_80_42_rejects_2600_as_input(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _trace_line("中国能数标识", 0.9355, 357.0, 271.0, 512.0, 297.0),
        _trace_line("口", 0.9921, 450.0, 334.0, 465.0, 345.0),
        _trace_line("口", 0.7077, 451.0, 383.0, 463.0, 394.0),
        _trace_line("生产者名称", 0.8615, 346.0, 433.0, 382.0, 448.0),
        _trace_line("报核型号", 0.6469, 348.0, 451.0, 376.0, 466.0),
        _trace_line("能效比 3.21", 0.9974, 346.0, 480.0, 534.0, 499.0),
        _trace_line("输入功率(W)", 0.8565, 348.0, 514.0, 404.0, 533.0),
        _trace_line("制冷量(W) 2600", 0.9374, 348.0, 531.0, 530.0, 554.0),
        _trace_line("810", 0.92, 520.0, 514.0, 575.0, 533.0),
        _trace_line("依据国家标准 GB12021.3-2010", 0.9, 260.0, 590.0, 700.0, 620.0),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    obs = body["observability"]

    assert "input_equals_cooling_capacity" in obs.get("input_binding_risk_flags", [])
    assert obs.get("input_candidate_switch_reason")
    assert any(abs(float(x["value"]) - 2600.0) < 1e-6 for x in obs.get("excluded_input_candidates", []))

    if body["success"]:
        assert body["algorithm_path"] == "algorithm2"
        assert body["power_w"] == pytest.approx(349.31, abs=0.4)
    else:
        assert body["error_code"] == "NEEDS_USER_INPUT"
    assert body.get("power_w") != pytest.approx(573.06, abs=0.01)


def test_ac_algorithm2_low_risk_not_regressed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _trace_line("中国能效标识", 0.9763, 68.0, 68.0, 705.0, 163.0),
        _trace_line("CHINA ENERGYLABEL", 0.9701, 64.0, 143.0, 705.0, 211.0),
        _trace_line("广东美的制冷设备有限公司", 0.9837, 260.0, 195.0, 706.0, 248.0),
        _trace_line("生产者名称 KFR-35GW/DY-PA402(D3)", 0.9624, 64.0, 227.0, 707.0, 294.0),
        _trace_line("规格型号", 0.9356, 64.0, 270.0, 232.0, 315.0),
        _trace_line("耗能低", 0.9985, 26.0, 375.0, 138.0, 418.0),
        _trace_line("2", 0.999, 343.0, 438.0, 385.0, 476.0),
        _trace_line("耗能高", 0.9993, 28.0, 527.0, 137.0, 566.0),
        _trace_line("能效比 3.29", 0.9992, 56.0, 673.0, 724.0, 740.0),
        _trace_line("输人功率（W） 1080", 0.9874, 59.0, 775.0, 726.0, 831.0),
        _trace_line("制冷量（W） 3550", 0.9804, 60.0, 840.0, 726.0, 895.0),
        _trace_line("依据国家标准：GB12021.3-2010", 0.982, 133.0, 971.0, 643.0, 1022.0),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    assert body["success"] is True
    assert body["algorithm_path"] == "algorithm2"
    assert body["power_w"] == pytest.approx(465.75, abs=0.2)
    assert body["observability"].get("input_binding_risk_flags") == []


def test_ac_algorithm2_no_fallback_returns_needs_user_input(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("中国能效标识", 0, 0.99),
        _line("能效比 3.21", 1, 0.95),
        _line("输入功率(W)", 2, 0.92),
        _line("制冷量(W) 2600", 3, 0.94),
        _line("GB12021.3-2010", 4, 0.93),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    assert body["success"] is False
    assert body["error_code"] == "NEEDS_USER_INPUT"
    assert body["needs_user_input"]["field"] == "power_w"
    assert "input_fallback_missing" in body["observability"].get("input_binding_risk_flags", [])
    assert body["diagnosis_mode"] == "needs_user_input"
    assert "manual_power" in body["recommended_next_input"]


def test_result_fetch_contains_diagnosis_support_fields(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("\u4e2d\u56fd\u80fd\u6548\u6807\u8bc6", 0, 0.99),
        _line("\u7efc\u5408\u8017\u7535\u91cf(\u5343\u74e6\u65f6/24\u5c0f\u65f6) 1.08", 1, 0.96),
        _line("GB12021.2-2015", 2, 0.96),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR")
    body = res.json()
    assert body["success"] is True
    request_id = body["request_id"]

    fetch = client.get(f"/api/v1/prototype/result/{request_id}")
    fetch_body = fetch.json()
    assert fetch.status_code == 200
    assert fetch_body["success"] is True
    data = fetch_body["data"]
    assert data["diagnosis_mode"] in {"confident", "needs_review", "needs_user_input", "fallback"}
    assert isinstance(data["review_reasons"], list)
    assert isinstance(data["recommended_next_input"], list)
    assert isinstance(data["user_visible_warnings"], list)
    assert data["result_state"] in {"usable", "usable_with_review", "needs_user_input", "fallback_required", "failed"}
    assert isinstance(data["save_allowed"], bool)
    assert isinstance(data["next_input_codes"], list)
    assert isinstance(data["next_input_labels"], list)
