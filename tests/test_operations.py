from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import operations


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(operations, "DB_PATH", tmp_path / "test.db")
    app = FastAPI()
    app.include_router(operations.router)
    return TestClient(app)


def test_lookup_customer_returns_orders(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/operations/agent/execute", json={
        "request": "Show this customer's latest order and account status",
        "customer_id": "CUST-1001",
    })
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "completed"
    assert body["customer"]["name"] == "Northstar Labs"
    assert body["orders"][0]["order_id"] == "ORD-9001"
    assert body["planner_mode"] == "demo"


def test_follow_up_requires_approval_before_task_creation(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/operations/agent/execute", json={
        "request": "Create a follow-up task to call the customer tomorrow",
        "customer_id": "CUST-1001",
    })
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "awaiting_approval"
    assert client.get("/operations/tasks").json() == []

    approval = client.post(
        f"/operations/agent/runs/{body['run_id']}/approval",
        json={"approved": True},
    )
    assert approval.status_code == 200
    assert approval.json()["status"] == "completed"
    tasks = client.get("/operations/tasks").json()
    assert len(tasks) == 1
    assert "call the customer" in tasks[0]["description"]


def test_rejected_action_never_creates_task(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    run = client.post("/operations/agent/execute", json={
        "request": "Please create a follow-up task for this customer",
        "customer_id": "CUST-1001",
    }).json()
    response = client.post(
        f"/operations/agent/runs/{run['run_id']}/approval",
        json={"approved": False},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert client.get("/operations/tasks").json() == []


def test_unknown_customer_returns_404(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/operations/agent/execute", json={
        "request": "Show customer details",
        "customer_id": "DOES-NOT-EXIST",
    })
    assert response.status_code == 404
