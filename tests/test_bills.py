import os
import re

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true")

import pytest
from fastapi.testclient import TestClient

from app.billing import inr, rupees_in_words
from app.db import Base, engine
from app.main import app

GST_OK = "27AAPFU0939F1ZV"
SHOP = {"name": "Sharma Hardware", "address": "Main Road, Patna", "phone": "9876543210",
        "gstin": "29ABCDE1234F1Z5", "gst_percent": 18, "bill_prefix": "HS", "footer": "Dhanyavaad", "default_format": "a4"}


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


def product(client, owner, name, price, stock=50):
    return client.post("/products", json={"name": name, "category_id": 3, "price": price, "stock_qty": stock},
                       headers=owner).json()["id"]


def order(client, cust, pid, qty=1, **extra):
    return client.post("/requests", headers=cust, json={"items": [{"product_id": pid, "qty": qty}], **extra})


def move(client, owner, rid, *states):
    for st in states:
        assert client.patch(f"/requests/{rid}/status", json={"status": st}, headers=owner).status_code == 200


def test_helpers():
    assert inr(1234567.5) == "₹12,34,567.50" and inr(99) == "₹99.00"
    assert rupees_in_words(236.5) == "Rupees Two Hundred Thirty Six and Fifty Paise Only"
    assert rupees_in_words(123456) == "Rupees One Lakh Twenty Three Thousand Four Hundred Fifty Six Only"


def test_shop_settings(client):
    owner, dev, cust = login(client, "9000000001"), login(client, "9000000002"), login(client, "9000000003")
    d = client.get("/bills/settings", headers=owner).json()
    assert d["name"] == "Hardware Shop" and d["gstin"] == "" and d["gst_percent"] == 0   # GST by default band
    assert {f["id"] for f in d["formats"]} == {"a4", "a5", "letter", "thermal80", "thermal58"}
    assert client.put("/bills/settings", json={**SHOP, "gstin": ""}, headers=owner).status_code == 400   # % bina GST number
    assert client.put("/bills/settings", json={**SHOP, "gstin": "123"}, headers=owner).status_code == 422
    assert client.put("/bills/settings", json={**SHOP, "default_format": "legal"}, headers=owner).status_code == 422
    assert client.put("/bills/settings", json={**SHOP, "gstin": "", "gst_percent": 0}, headers=owner).status_code == 200  # GST optional
    assert client.put("/bills/settings", json=SHOP, headers=owner).status_code == 200
    assert client.get("/bills/settings", headers=dev).json()["gstin"] == "29ABCDE1234F1Z5"
    assert client.put("/bills/settings", json=SHOP, headers=dev).status_code == 403
    assert client.get("/bills/settings", headers=cust).status_code == 403


def test_customer_gstin_is_optional_and_validated(client):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    pid = product(client, owner, "Nut", 10)
    assert order(client, cust, pid).status_code == 201                                  # GST ke bina chalta hai
    r = order(client, cust, pid, gstin=GST_OK.lower(), bill_name="Ram Traders")
    assert r.status_code == 201 and r.json()["gstin"] == GST_OK and r.json()["bill_name"] == "Ram Traders"
    assert order(client, cust, pid, gstin="BADGST").status_code == 422


def test_bill_flow_with_gst(client):
    owner, cust, other = login(client, "9000000001"), login(client, "9000000003"), login(client, "9000000004")
    client.put("/bills/settings", json=SHOP, headers=owner)
    pid = product(client, owner, "Pipe 3/4", 236)
    rid = order(client, cust, pid, gstin=GST_OK, bill_name="Ram Traders").json()["id"]

    assert client.post(f"/bills/request/{rid}", json={}, headers=owner).status_code == 400   # pending ka bill nahi
    move(client, owner, rid, "accepted")
    b = client.post(f"/bills/request/{rid}", json={}, headers=owner)
    assert b.status_code == 200
    b = b.json()
    assert b["customer_gstin"] == GST_OK and b["customer_name"] == "Ram Traders" and b["total"] == 236.0
    assert b["tax"] == {"gst_percent": 18.0, "taxable": 200.0, "cgst": 18.0, "sgst": 18.0}
    assert client.post(f"/bills/request/{rid}", json={}, headers=owner).json()["id"] == b["id"]   # dobara nahi banta
    assert client.post(f"/bills/request/{rid}", json={}, headers=cust).status_code == 403

    assert client.get(f"/bills/request/{rid}", headers=cust).status_code == 200
    assert client.get(f"/bills/request/{rid}", headers=other).status_code == 404            # dusre ka bill nahi
    assert client.patch(f"/bills/{b['id']}", json={"customer_name": "Ram & Sons", "customer_gstin": GST_OK,
                                                   "customer_address": "Patna"}, headers=owner).status_code == 200

    link = client.post(f"/bills/{b['id']}/print-link", json={"format": "a4"}, headers=owner).json()["path"]
    page = client.get(link)
    assert page.status_code == 200
    for text in ("TAX INVOICE", GST_OK, "29ABCDE1234F1Z5", b["bill_no"], "CGST @ 9%", "Ram &amp; Sons", "size: A4"):
        assert text in page.text
    micro = client.get(client.post(f"/bills/{b['id']}/print-link", json={"format": "thermal58"}, headers=owner).json()["path"])
    assert "58mm auto" in micro.text and "size: A4" not in micro.text
    for fmt, size in (("a5", "A5"), ("letter", "Letter"), ("thermal80", "80mm auto")):
        h = client.get(client.post(f"/bills/{b['id']}/print-link", json={"format": fmt}, headers=owner).json()["path"])
        assert f"size: {size}" in h.text
    assert client.get(client.post(f"/bills/{b['id']}/print-link", json={}, headers=cust).json()["path"]).status_code == 200
    assert client.post(f"/bills/{b['id']}/print-link", json={"format": "legal"}, headers=owner).status_code == 400
    assert client.post(f"/bills/{b['id']}/print-link", json={}, headers=other).status_code == 404

    assert client.get(link[:-3] + "xyz").status_code == 401                                 # kharab token
    rid2 = order(client, cust, pid).json()["id"]
    move(client, owner, rid2, "accepted")
    b2 = client.post(f"/bills/request/{rid2}", json={}, headers=owner).json()
    assert b2["bill_no"] != b["bill_no"]
    other_path = f"/bills/{b2['id']}/print?format=a4&t=" + link.split("&t=")[1]
    assert client.get(other_path).status_code == 401                                        # token dusre bill par nahi chalta
    assert client.get(f"/bills/{b['id']}/print?format=a4&t=" + owner["Authorization"].split()[1]).status_code == 401  # login token se nahi


def test_bill_without_gst_is_plain_cash_memo(client):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    client.put("/bills/settings", json={**SHOP, "gstin": "", "gst_percent": 0}, headers=owner)
    pid = product(client, owner, "Washer", 5)
    rid = order(client, cust, pid, qty=3).json()["id"]
    move(client, owner, rid, "accepted", "ready", "delivered")
    b = client.post(f"/bills/request/{rid}", json={}, headers=owner).json()
    assert b["tax"] is None and b["customer_gstin"] == ""
    link = client.post(f"/bills/{b['id']}/print-link", json={}, headers=owner).json()["path"]
    html = client.get(link).text
    assert "BILL / CASH MEMO" in html and "CGST" not in html and "GSTIN" not in html