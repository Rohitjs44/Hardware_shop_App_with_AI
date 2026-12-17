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
    t = client.post("/auth/verify-otp", json={"phone": phone, "otp": otp}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def add(client, owner, name, price, stock):
    body = {"name": name, "category_id": 3, "price": price, "stock_qty": stock}
    return client.post("/products", json=body, headers=owner).json()["id"]


def test_product_and_sales_dashboards(client):
    owner, cust, dev = login(client, "9000000001"), login(client, "9000000003"), login(client, "9000000002")
    pipe = add(client, owner, "Pipe", 100, 10)      # theek
    add(client, owner, "Tap", 200, 3)               # kam (limit 5)
    add(client, owner, "Valve", 50, 0)              # khatam

    rid = client.post("/requests", headers=cust, json={"items": [{"product_id": pipe, "qty": 2}]}).json()["id"]
    for st in ("accepted", "ready", "delivered"):
        assert client.patch(f"/requests/{rid}/status", json={"status": st}, headers=owner).status_code == 200

    pd = client.get("/dashboard/products", headers=owner).json()
    assert (pd["total"], pd["ok"], pd["low"], pd["out"]) == (3, 1, 1, 1)     # Pipe ka stock 8 bacha
    assert pd["stock_value"] == 8 * 100 + 3 * 200
    assert pd["by_category"][0]["category"] == "Pipes" and pd["by_category"][0]["out"] == 1

    out = client.get("/dashboard/availability?status=out", headers=owner).json()
    assert [p["name"] for p in out] == ["Valve"]
    allp = client.get("/dashboard/availability", headers=owner).json()
    assert [p["availability"] for p in allp] == ["out", "low", "ok"]          # pehle khatam, phir kam
    assert client.get("/dashboard/availability?status=bad", headers=owner).status_code == 400

    s = client.get("/dashboard/sales?period=7d", headers=owner).json()
    assert s["orders"] == 1 and s["revenue"] == 200.0 and s["avg_order"] == 200.0
    assert s["top_products"][0] == {"name": "Pipe", "qty": 2, "revenue": 200.0}
    assert sum(d["revenue"] for d in s["by_day"]) == 200.0 and len(s["by_day"]) == 7
    assert client.get("/dashboard/sales?period=today", headers=owner).json()["revenue"] == 200.0
    assert client.get("/dashboard/sales?period=bad", headers=owner).status_code == 400

    assert client.get("/dashboard/sales", headers=dev).status_code == 200      # developer dekh sakta hai
    assert client.get("/dashboard/sales", headers=cust).status_code == 403     # customer nahi
    assert client.get("/dashboard/products", headers=cust).status_code == 403