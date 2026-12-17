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


def add(client, owner, name, price, cat=3):
    return client.post("/products", json={"name": name, "category_id": cat, "price": price, "stock_qty": 50},
                       headers=owner).json()["id"]


def quote(client, who, pid, qty=2):
    return client.post("/discounts/quote", json={"items": [{"product_id": pid, "qty": qty}]}, headers=who).json()


def test_discounts(client):
    owner, dev, cust, other = (login(client, p) for p in ("9000000001", "9000000002", "9000000003", "9000000004"))
    pipe = add(client, owner, "Pipe", 100, cat=3)
    tap = add(client, owner, "Tap", 200, cat=4)
    cust_id = client.get("/auth/me", headers=cust).json()["id"]

    # sirf owner: customer aur developer ko access nahi
    body = {"kind": "public", "name": "Diwali Sale", "percent": 10}
    for who in (cust, dev):
        assert client.get("/discounts", headers=who).status_code == 403
        assert client.post("/discounts", json=body, headers=who).status_code == 403
        assert client.get("/discounts/customer-search", headers=who).status_code == 403

    # galat input
    assert client.post("/discounts", json={**body, "percent": 0}, headers=owner).status_code == 422
    assert client.post("/discounts", json={**body, "percent": 95}, headers=owner).status_code == 422
    assert client.post("/discounts", json={**body, "kind": "customer"}, headers=owner).status_code == 422
    assert client.post("/discounts", json={**body, "scope": "category"}, headers=owner).status_code == 422
    assert client.post("/discounts", json={**body, "starts_on": "2026-11-10", "ends_on": "2026-11-01"}, headers=owner).status_code == 422
    owner_id = client.get("/auth/me", headers=owner).json()["id"]
    assert client.post("/discounts", json={"kind": "customer", "name": "x", "percent": 5, "customer_id": owner_id},
                       headers=owner).status_code == 400

    # sale discount (sabko dikhta hai)
    d1 = client.post("/discounts", json=body, headers=owner)
    assert d1.status_code == 201
    d1 = d1.json()
    for who in (cust, other):
        offers = client.get("/discounts/public", headers=who).json()
        assert [(o["name"], o["percent"]) for o in offers] == [("Diwali Sale", 10)]
        lst = client.get("/products?query=Pipe", headers=who).json()[0]
        assert (lst["sale_price"], lst["discount_percent"], lst["discount_label"]) == (90.0, 10, "Diwali Sale")

    # khaas customer ka discount: Pipes category par 25%
    d2 = client.post("/discounts", json={"kind": "customer", "name": "Ramesh regular", "percent": 25,
                                         "customer_id": cust_id, "scope": "category", "scope_id": 3}, headers=owner)
    assert d2.status_code == 201 and d2.json()["customer"]["id"] == cust_id
    d2 = d2.json()

    # ye kisi aur ko nahi dikhta: na offers mein, na product list mein
    for who in (cust, other):
        assert "Ramesh regular" not in str(client.get("/discounts/public", headers=who).json())
        assert client.get("/products?query=Pipe", headers=who).json()[0]["sale_price"] == 90.0
    assert client.get("/products?query=Tap", headers=cust).json()[0]["sale_price"] == 180.0     # sale sab products par

    # quote: customer ko apna (25% > 10%), doosre ko sirf sale. Jodte nahi.
    q = quote(client, cust, pipe)
    assert q["lines"][0]["price"] == 75.0 and q["total"] == 150.0 and q["savings"] == 50.0
    assert q["lines"][0]["discount_label"] == "Special discount"
    assert quote(client, other, pipe)["lines"][0]["price"] == 90.0
    assert quote(client, cust, tap)["lines"][0]["price"] == 180.0         # khaas discount sirf Pipes par

    # order mein wahi price lagta hai, aur bill mein discount dikhta hai
    r = client.post("/requests", headers=cust, json={"items": [{"product_id": pipe, "qty": 2}]}).json()
    it = r["items"][0]
    assert (it["price_at_request"], it["mrp"], it["discount_percent"]) == (75.0, 100.0, 25) and r["total"] == 150.0
    assert client.post("/requests", headers=other, json={"items": [{"product_id": pipe, "qty": 2}]}).json()["total"] == 180.0
    client.patch(f"/requests/{r['id']}/status", json={"status": "accepted"}, headers=owner)
    bill = client.post(f"/bills/request/{r['id']}", json={}, headers=owner).json()
    assert bill["total"] == 150.0 and bill["discount_total"] == 50.0
    link = client.post(f"/bills/{bill['id']}/print-link", json={}, headers=owner).json()["path"]
    html = client.get(link).text
    assert "MRP total" in html and "Discount" in html and "Aapki bachat" in html

    # owner khaas discount dekh sakta hai, customer-search chalta hai
    names = [d["name"] for d in client.get("/discounts", headers=owner).json()]
    assert set(names) == {"Diwali Sale", "Ramesh regular"}
    assert [c["id"] for c in client.get("/discounts/customer-search?query=9000000003", headers=owner).json()] == [cust_id]

    # band karna, tareekh, aur hatana
    assert client.patch(f"/discounts/{d1['id']}", json={"is_active": False}, headers=owner).json()["running"] is False
    assert quote(client, other, pipe)["lines"][0]["price"] == 100.0
    assert client.patch(f"/discounts/{d1['id']}", json={"is_active": True, "ends_on": "2020-01-01"}, headers=owner).status_code == 200
    assert quote(client, other, pipe)["lines"][0]["price"] == 100.0       # tareekh nikal chuki
    assert client.patch(f"/discounts/{d1['id']}", json={"ends_on": None}, headers=owner).json()["ends_on"] is None
    assert quote(client, other, pipe)["lines"][0]["price"] == 90.0
    assert client.delete(f"/discounts/{d2['id']}", headers=owner).status_code == 204
    assert quote(client, cust, pipe)["lines"][0]["price"] == 90.0
    assert client.patch(f"/discounts/{d2['id']}", json={"is_active": False}, headers=owner).status_code == 404

    # audit log mein khaas discount ka % nahi
    logs = client.get("/admin/audit-logs", headers=dev).json()
    mine = [x for x in logs if x["entity"] == "discount" and x["detail"].get("kind") == "customer"]
    assert mine and all("percent" not in x["detail"] for x in mine)