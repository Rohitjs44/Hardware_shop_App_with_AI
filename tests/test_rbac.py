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
    with TestClient(app) as c:       # lifespan chalta hai (tables + categories)
        yield c
    Base.metadata.drop_all(engine)


def login(client, phone):
    otp = client.post("/auth/send-otp", json={"phone": phone}).json()["otp"]
    r = client.post("/auth/verify-otp", json={"phone": phone, "otp": otp}).json()
    return {"Authorization": f"Bearer {r['access_token']}"}, r["role"]


PRODUCT = {"name": "CPVC Elbow", "brand": "Astral", "category_id": 3, "size": '3/4"',
           "unit": "piece", "price": 45, "stock_qty": 3, "low_stock_limit": 5}


def test_roles_assigned(client):
    assert login(client, "9000000001")[1] == "owner"
    assert login(client, "9000000002")[1] == "developer"
    assert login(client, "9000000003")[1] == "customer"


def test_no_token(client):
    assert client.get("/products").status_code in (401, 403)


def test_customer_cannot_write_or_admin(client):
    h, _ = login(client, "9000000003")
    assert client.post("/products", json=PRODUCT, headers=h).status_code == 403
    assert client.get("/admin/users", headers=h).status_code == 403
    assert client.get("/products/low-stock", headers=h).status_code == 403


def test_owner_flow(client):
    owner, _ = login(client, "9000000001")
    cust, _ = login(client, "9000000003")
    pid = client.post("/products", json=PRODUCT, headers=owner).json()["id"]
    assert client.patch(f"/products/{pid}/price", json={"price": 50}, headers=owner).json()["price"] == 50
    assert len(client.get("/products/low-stock", headers=owner).json()) == 1
    assert len(client.get("/products?query=elbow", headers=cust).json()) == 1
    client.delete(f"/products/{pid}", headers=owner)
    assert client.get(f"/products/{pid}", headers=cust).status_code == 404   # customer ko hidden
    assert client.get(f"/products/{pid}", headers=owner).status_code == 200  # owner ko dikhta hai


def test_developer_changes_role(client):
    dev, _ = login(client, "9000000002")
    users = client.get("/admin/users", headers=dev).json()
    cust = next(u for u in users if u["phone"] == "9000000003")
    r = client.patch(f"/admin/users/{cust['id']}/role", json={"role": "owner"}, headers=dev)
    assert r.json()["role"] == "owner"
    assert client.get("/admin/audit-logs", headers=dev).status_code == 200
