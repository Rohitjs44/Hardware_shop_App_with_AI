import os

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true")

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


def login(client, phone):
    otp = client.post("/auth/send-otp", json={"phone": phone}).json()["otp"]
    r = client.post("/auth/verify-otp", json={"phone": phone, "otp": otp}).json()
    return {"Authorization": f"Bearer {r['access_token']}"}


def add_product(client, owner, name, price, stock):
    body = {"name": name, "category_id": 3, "price": price, "stock_qty": stock}
    return client.post("/products", json=body, headers=owner).json()["id"]


def test_full_flow(client):
    owner, alice, bob = login(client, "9000000001"), login(client, "9000000003"), login(client, "9000000004")
    elbow = add_product(client, owner, "Elbow", 45, 10)
    tape = add_product(client, owner, "Tape", 20, 1)

    r = client.post("/requests", headers=alice, json={"items": [
        {"product_id": elbow, "qty": 4}, {"product_id": tape, "qty": 1}]})
    assert r.status_code == 201
    req = r.json()
    assert req["status"] == "pending" and req["total"] == 200.0

    # price badalne par purani request ka price nahi badalta
    client.patch(f"/products/{elbow}/price", json={"price": 99}, headers=owner)
    assert client.get(f"/requests/{req['id']}", headers=alice).json()["total"] == 200.0

    # privacy: Bob ko Alice ki request nahi dikhni chahiye
    assert client.get(f"/requests/{req['id']}", headers=bob).status_code == 404
    assert client.get("/requests/mine", headers=bob).json() == []
    assert len(client.get("/requests/mine", headers=alice).json()) == 1

    # customer status nahi badal sakta, owner request nahi bhej sakta
    assert client.patch(f"/requests/{req['id']}/status", json={"status": "accepted"}, headers=alice).status_code == 403
    assert client.post("/requests", headers=owner, json={"items": [{"product_id": elbow, "qty": 1}]}).status_code == 403

    # galat transition
    assert client.patch(f"/requests/{req['id']}/status", json={"status": "delivered"}, headers=owner).status_code == 400

    # accept: stock ghatta hai
    ok = client.patch(f"/requests/{req['id']}/status", json={"status": "accepted"}, headers=owner)
    assert ok.status_code == 200
    assert client.get(f"/products/{elbow}", headers=owner).json()["stock_qty"] == 6
    for st in ("ready", "delivered"):
        assert client.patch(f"/requests/{req['id']}/status", json={"status": st}, headers=owner).status_code == 200

    # accepted ke baad cancel nahi
    assert client.patch(f"/requests/{req['id']}/cancel", headers=alice).status_code == 400


def test_stock_and_cancel(client):
    owner, alice = login(client, "9000000001"), login(client, "9000000003")
    p = add_product(client, owner, "Valve", 100, 2)
    rid = client.post("/requests", headers=alice, json={"items": [{"product_id": p, "qty": 5}]}).json()["id"]
    assert client.patch(f"/requests/{rid}/status", json={"status": "accepted"}, headers=owner).status_code == 400
    assert client.patch(f"/requests/{rid}/cancel", headers=alice).json()["status"] == "cancelled"


def test_developer_read_only_and_bad_input(client):
    owner, dev, alice = login(client, "9000000001"), login(client, "9000000002"), login(client, "9000000003")
    p = add_product(client, owner, "Bend", 30, 5)
    rid = client.post("/requests", headers=alice, json={"items": [{"product_id": p, "qty": 1}]}).json()["id"]
    assert client.get("/requests", headers=dev).status_code == 200
    assert client.patch(f"/requests/{rid}/status", json={"status": "accepted"}, headers=dev).status_code == 403
    assert client.get("/requests", headers=alice).status_code == 403
    assert client.post("/requests", headers=alice, json={"items": []}).status_code == 422
    assert client.post("/requests", headers=alice, json={"items": [{"product_id": 9999, "qty": 1}]}).status_code == 400
    dup = {"items": [{"product_id": p, "qty": 1}, {"product_id": p, "qty": 2}]}
    assert client.post("/requests", headers=alice, json=dup).status_code == 400


def test_pending_count(client):
    owner, alice = login(client, "9000000001"), login(client, "9000000003")
    before = client.get("/requests/pending-count", headers=owner).json()["pending"]
    p = add_product(client, owner, "Socket", 50, 5)
    client.post("/requests", headers=alice, json={"items": [{"product_id": p, "qty": 1}]})
    assert client.get("/requests/pending-count", headers=owner).json()["pending"] == before + 1
    assert client.get("/requests/pending-count", headers=alice).status_code == 403