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


def _estimate(client: TestClient, **data):
    payload = {
        "hours_per_day": "8",
        "days": "30",
        "landlord_rate_yuan_per_kwh": "1.5",
        **{k: str(v) for k, v in data.items()},
    }
    return client.post(
        "/api/v1/prototype/estimate",
        data=payload,
        files={"image": ("mock.jpg", b"mock", "image/jpeg")},
    )


def test_air_conditioner_algorithm1_path(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("中国能效标识", 0, 0.99),
        _line("制冷季节耗电量（kWh） 762", 1, 0.95),
        _line("输入功率（W） 1060", 2, 0.94),
        _line("制冷量（W） 3500", 3, 0.94),
        _line("依据国家标准：GB21455-2019", 4, 0.93),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="AIR_CONDITIONER_INVERTER")
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["algorithm_path"] == "algorithm1"
    assert body["source"] == "season_kwh_1136"
    assert body["detected_device_type"] == "AIR_CONDITIONER_INVERTER"


def test_refrigerator_daily_kwh(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("中国能效标识", 0, 0.99),
        _line("综合耗电量（千瓦时/24小时） 0.58", 1, 0.96),
        _line("依据国家标准：GB12021.2-2015", 2, 0.96),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR", days=30)
    body = res.json()
    assert body["success"] is True
    assert body["algorithm_path"] == "fridge_daily_kwh_24h"
    assert body["energy"]["default_kwh"] == 17.4
    assert body["bill"]["default_yuan"] == 26.1


def test_washing_machine_cycle_with_cycles(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("额定耗电量 0.85 千瓦时/工作周期", 0, 0.93),
        _line("洗衣机", 1, 0.99),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="WASHING_MACHINE", cycles=12)
    body = res.json()
    assert body["success"] is True
    assert body["algorithm_path"] == "washing_kwh_per_cycle"
    assert body["energy"]["default_kwh"] == 10.2


def test_washing_machine_needs_cycles_input(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("额定耗电量 0.85 千瓦时/工作周期", 0, 0.93),
        _line("洗衣机", 1, 0.99),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="WASHING_MACHINE")
    body = res.json()
    assert body["success"] is False
    assert body["algorithm_path"] == "washing_kwh_per_cycle"
    assert body["needs_user_input"]["field"] == "cycles"


def test_water_heater_load_band(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("储水式电热水器", 0, 0.96),
        _line("额定功率 2000W", 1, 0.95),
        _line("24小时固有能耗系数 0.8", 2, 0.91),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="ELECTRIC_WATER_HEATER", hours_per_day=2, days=30)
    body = res.json()
    assert body["success"] is True
    assert body["algorithm_path"] == "water_heater_rated_power_band"
    assert body["energy"]["min_kwh"] == 102.0
    assert body["energy"]["default_kwh"] == 114.0
    assert body["energy"]["max_kwh"] == 120.0


def test_generic_power_from_va(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [_line("吹风机 输入 220V 5A", 0, 0.94)]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="HAIR_DRYER", hours_per_day=1, days=30)
    body = res.json()
    assert body["success"] is True
    assert body["algorithm_path"] == "generic_power_hair_dryer"
    assert body["power_w"] == 1100.0
    assert body["energy"]["default_kwh"] == 31.35


def test_device_mismatch_warning(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("中国能效标识", 0, 0.99),
        _line("制冷季节耗电量（kWh） 762", 1, 0.95),
        _line("输入功率（W） 1060", 2, 0.94),
        _line("制冷量（W） 3500", 3, 0.94),
        _line("依据国家标准：GB21455-2019", 4, 0.93),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR")
    body = res.json()
    assert body["success"] is True
    assert body["detected_device_type"] == "AIR_CONDITIONER_INVERTER"
    assert body["device_mismatch_warning"] is not None
    assert body["algorithm_path"] == "algorithm1"
