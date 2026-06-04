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


def _estimate(
    client: TestClient,
    *,
    image_bytes: bytes = b"mock",
    filename: str = "mock.jpg",
    file_content_type: str = "image/jpeg",
    **data,
):
    payload = {
        "hours_per_day": "8",
        "days": "30",
        "landlord_rate_yuan_per_kwh": "1.5",
        **{k: str(v) for k, v in data.items()},
    }
    return client.post(
        "/api/v1/prototype/estimate",
        data=payload,
        files={"image": (filename, image_bytes, file_content_type)},
    )


def test_default_image_source_is_file(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("CHINA ENERGY LABEL", 0, 0.99),
        _line("kWh/24h 1.08", 1, 0.96),
        _line("GB12021.2-2015", 2, 0.95),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR")
    body = res.json()
    assert body["success"] is True
    obs = body["observability"]
    assert obs["image_source"] == "file"
    assert obs["upload_filename"] == "mock.jpg"
    assert obs["upload_content_type"] == "image/jpeg"
    assert obs["upload_size_bytes"] == 4
    assert obs["image_decode_success"] is True


def test_camera_source_observability_with_missing_capture_size(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("kWh/24h 1.08", 0, 0.96),
        _line("GB12021.2-2015", 1, 0.95),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(client, device_type="REFRIGERATOR", image_source="camera")
    body = res.json()
    assert body["success"] is True
    obs = body["observability"]
    assert obs["image_source"] == "camera"
    assert "camera_capture_size_bytes_missing" in obs["upload_warnings"]


def test_camera_jpeg_capture_meta_is_accepted(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [
        _line("kWh/24h 1.08", 0, 0.96),
        _line("GB12021.2-2015", 1, 0.95),
    ]
    _mock_ocr_pipeline(monkeypatch, lines)
    res = _estimate(
        client,
        device_type="REFRIGERATOR",
        image_source="camera",
        capture_mime="image/jpeg",
        capture_width=1080,
        capture_height=1920,
        capture_size_bytes=998877,
    )
    body = res.json()
    assert body["success"] is True
    obs = body["observability"]
    assert obs["image_source"] == "camera"
    assert obs["capture_mime"] == "image/jpeg"
    assert obs["capture_width"] == 1080
    assert obs["capture_height"] == 1920
    assert obs["capture_size_bytes"] == 998877


def test_camera_invalid_capture_mime_returns_invalid_image(client: TestClient) -> None:
    res = _estimate(client, device_type="REFRIGERATOR", image_source="camera", capture_mime="text/plain")
    body = res.json()
    assert body["success"] is False
    assert body["error_code"] == "INVALID_IMAGE"
    assert "invalid capture_mime" in body["message"]


def test_empty_image_returns_invalid_image(client: TestClient) -> None:
    res = _estimate(client, image_bytes=b"", device_type="REFRIGERATOR")
    body = res.json()
    assert body["success"] is False
    assert body["error_code"] == "INVALID_IMAGE"


def test_image_too_large_returns_image_too_large(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "MAX_IMAGE_BYTES", 3)
    res = _estimate(client, image_bytes=b"1234", device_type="REFRIGERATOR")
    body = res.json()
    assert body["success"] is False
    assert body["error_code"] == "IMAGE_TOO_LARGE"


def test_decode_failure_returns_image_decode_failed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def _boom(_: bytes):
        raise ValueError("decode failed")

    monkeypatch.setattr(main, "decode_image_bytes", _boom)
    res = _estimate(client, device_type="REFRIGERATOR")
    body = res.json()
    assert body["success"] is False
    assert body["error_code"] in {"IMAGE_DECODE_FAILED", "INVALID_IMAGE"}
    assert body["observability"]["image_decode_success"] is False
