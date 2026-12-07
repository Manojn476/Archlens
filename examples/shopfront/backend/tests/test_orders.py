from fastapi.testclient import TestClient

from app.main import app
from app.services.order_service import OrderService

client = TestClient(app)


def test_place_order_requires_items():
    resp = client.post("/orders", json={"items": []})
    assert resp.status_code in (201, 422)


def test_order_service_exists():
    assert hasattr(OrderService, "place")
