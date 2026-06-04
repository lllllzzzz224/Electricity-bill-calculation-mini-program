from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app import main


@pytest.fixture
def client() -> TestClient:
    main.RESULT_STORE.clear()
    main.LEDGER_SERVICE.clear()
    return TestClient(main.app)


def _seed_estimate_result(request_id: str, *, monthly_yuan: float, monthly_kwh: float, confidence: float = 0.91) -> None:
    main.RESULT_STORE[request_id] = {
        "success": True,
        "request_id": request_id,
        "device_type": "REFRIGERATOR",
        "detected_device_type": "REFRIGERATOR",
        "power_w": 180.0,
        "confidence": confidence,
        "algorithm_path": "fridge_daily_kwh_24h",
        "energy": {"min_kwh": monthly_kwh * 0.8, "default_kwh": monthly_kwh, "max_kwh": monthly_kwh * 1.2},
        "bill": {"min_yuan": monthly_yuan * 0.8, "default_yuan": monthly_yuan, "max_yuan": monthly_yuan * 1.2},
        "device_mismatch_warning": None,
        "diagnosis_mode": "confident",
        "user_visible_status": "识别结果可用于初步估算",
        "review_reasons": [],
        "recommended_next_input": [],
        "user_visible_warnings": ["当前识别结果可直接用于本月估算。"],
        "observability": {},
    }


def test_add_device_success(client: TestClient) -> None:
    _seed_estimate_result("ocr-r1", monthly_yuan=66.0, monthly_kwh=44.0)
    res = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-r1", "name": "主卧冰箱"}})
    body = res.json()
    assert res.status_code == 200
    assert body["success"] is True
    assert body["item"]["name"] == "主卧冰箱"
    assert body["item"]["monthly_yuan"] == 66.0


def test_limit_is_five_items(client: TestClient) -> None:
    for i in range(5):
        _seed_estimate_result(f"ocr-{i}", monthly_yuan=20 + i, monthly_kwh=12 + i)
        res = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": f"ocr-{i}"}})
        assert res.status_code == 200
    get_res = client.get("/api/v1/ledger/devices")
    assert get_res.status_code == 200
    assert get_res.json()["summary"]["device_count"] == 5


def test_sixth_returns_limit_exceeded(client: TestClient) -> None:
    for i in range(5):
        _seed_estimate_result(f"ocr-{i}", monthly_yuan=20 + i, monthly_kwh=12 + i)
        client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": f"ocr-{i}"}})
    _seed_estimate_result("ocr-6", monthly_yuan=88, monthly_kwh=55)
    res = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-6"}})
    body = res.json()
    assert res.status_code == 409
    assert body["detail"]["error_code"] == "LEDGER_LIMIT_EXCEEDED"


def test_delete_device_success(client: TestClient) -> None:
    _seed_estimate_result("ocr-del", monthly_yuan=60.0, monthly_kwh=40.0)
    created = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-del"}}).json()["item"]["id"]
    res = client.delete(f"/api/v1/ledger/devices/{created}")
    assert res.status_code == 200
    assert res.json()["success"] is True
    assert client.get("/api/v1/ledger/devices").json()["summary"]["device_count"] == 0


def test_clear_ledger_success(client: TestClient) -> None:
    for i in range(2):
        _seed_estimate_result(f"ocr-c{i}", monthly_yuan=30 + i, monthly_kwh=20 + i)
        client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": f"ocr-c{i}"}})
    res = client.delete("/api/v1/ledger/devices")
    assert res.status_code == 200
    assert res.json()["success"] is True
    assert client.get("/api/v1/ledger/devices").json()["summary"]["device_count"] == 0


def test_summary_total_monthly_yuan(client: TestClient) -> None:
    _seed_estimate_result("ocr-a", monthly_yuan=66.0, monthly_kwh=44.0)
    _seed_estimate_result("ocr-b", monthly_yuan=34.5, monthly_kwh=23.0)
    client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-a"}})
    client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-b"}})
    summary = client.get("/api/v1/ledger/devices").json()["summary"]
    assert summary["total_monthly_yuan"] == 100.5


def test_highest_cost_device_id(client: TestClient) -> None:
    _seed_estimate_result("ocr-low", monthly_yuan=40.0, monthly_kwh=26.0)
    _seed_estimate_result("ocr-high", monthly_yuan=90.0, monthly_kwh=60.0)
    low_id = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-low"}}).json()["item"]["id"]
    high_id = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-high"}}).json()["item"]["id"]
    summary = client.get("/api/v1/ledger/devices").json()["summary"]
    assert summary["highest_cost_device_id"] in {low_id, high_id}
    assert summary["highest_cost_device_id"] == high_id


def test_risk_level_rule(client: TestClient) -> None:
    _seed_estimate_result("ocr-risk", monthly_yuan=160.0, monthly_kwh=102.0)
    res = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-risk"}})
    assert res.status_code == 200
    item = res.json()["item"]
    assert item["risk_level"] == "high"


def test_ledger_keeps_diagnosis_support_fields(client: TestClient) -> None:
    _seed_estimate_result("ocr-diag", monthly_yuan=88.0, monthly_kwh=55.0, confidence=0.66)
    main.RESULT_STORE["ocr-diag"]["diagnosis_mode"] = "needs_review"
    main.RESULT_STORE["ocr-diag"]["user_visible_status"] = "这次铭牌识别不够稳定，建议复核"
    main.RESULT_STORE["ocr-diag"]["review_reasons"] = ["铭牌文字识别不够清晰", "输入功率字段可能识别不准"]
    main.RESULT_STORE["ocr-diag"]["recommended_next_input"] = ["retake_photo", "manual_power"]
    main.RESULT_STORE["ocr-diag"]["user_visible_warnings"] = ["关键字段置信度偏低，建议补拍后复核。"]
    res = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "ocr-diag"}})
    body = res.json()
    assert res.status_code == 200
    item = body["item"]
    assert item["diagnosis_mode"] == "needs_review"
    assert "manual_power" in item["recommended_next_input"]
    assert item["review_reasons"]


def test_missing_request_id_returns_source_not_found(client: TestClient) -> None:
    res = client.post("/api/v1/ledger/devices", json={"estimate_result": {"request_id": "not-exist"}})
    body = res.json()
    assert res.status_code == 404
    assert body["detail"]["error_code"] == "LEDGER_SOURCE_NOT_FOUND"
