import os
import re

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true", AUTH_MODE="otp")

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import Base, engine
from app.main import app
from app.routers import auth as auth_router


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        yield c
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def pin_mode(monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "pin")
    monkeypatch.setattr(settings, "staff_setup_code", "SETUP-123")
    monkeypatch.setattr(settings, "allow_staff_otp_demo", False)
    auth_router._fails.clear()


def reg(c, phone, pin, **kw):
    return c.post("/auth/register", json={"phone": phone, "pin": pin, **kw})


def log(c, phone, pin):
    return c.post("/auth/login", json={"phone": phone, "pin": pin})


def hdr(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_otp_is_off_in_pin_mode(client):
    assert client.post("/auth/send-otp", json={"phone": "9000000003"}).status_code == 404


def test_customer_register_and_login(client):
    r = reg(client, "9000000003", "1234", name="Rahul")
    assert r.status_code == 200 and r.json()["role"] == "customer"
    assert log(client, "9000000003", "1234").status_code == 200
    assert log(client, "9000000003", "9999").status_code == 401
    assert reg(client, "9000000003", "5555").status_code == 409          # doosra register nahi kar sakta
    assert reg(client, "9000000004", "abcd").status_code == 400          # customer ka PIN sirf digits
    assert reg(client, "9000000004", "12").status_code == 422            # bahut chhota


def test_staff_needs_setup_code_and_strong_password(client):
    assert reg(client, "9000000002", "StrongPass1").status_code == 403
    assert reg(client, "9000000002", "StrongPass1", setup_code="wrong").status_code == 403
    assert reg(client, "9000000002", "1234", setup_code="SETUP-123").status_code == 400
    assert reg(client, "9000000002", "StrongPass1", setup_code="SETUP-123").json()["role"] == "developer"
    assert reg(client, "9000000001", "OwnerPass99", setup_code="SETUP-123").json()["role"] == "owner"
    assert log(client, "9000000002", "StrongPass1").json()["role"] == "developer"


def test_lockout_after_5_wrong(client):
    reg(client, "9000000111", "1234")
    for _ in range(5):
        assert log(client, "9000000111", "0000").status_code == 401
    assert log(client, "9000000111", "1234").status_code == 429


def test_reset_and_change_pin(client):
    dev = hdr(log(client, "9000000002", "StrongPass1"))
    uid = next(u["id"] for u in client.get("/admin/users", headers=dev).json() if u["phone"] == "9000000003")
    assert client.post(f"/admin/users/{uid}/reset-pin", headers=dev).status_code == 200
    assert log(client, "9000000003", "1234").status_code == 401           # purana PIN band
    assert reg(client, "9000000003", "4321").status_code == 200           # naya set
    cust = hdr(log(client, "9000000003", "4321"))
    assert client.post("/auth/change-pin", json={"old_pin": "bad", "new_pin": "5678"}, headers=cust).status_code == 401
    assert client.post("/auth/change-pin", json={"old_pin": "4321", "new_pin": "5678"}, headers=cust).status_code == 200
    assert log(client, "9000000003", "5678").status_code == 200
    assert client.post(f"/admin/users/{uid}/reset-pin", headers=cust).status_code == 403   # customer admin nahi


def test_both_mode_customer_otp_staff_blocked(client, monkeypatch):
    monkeypatch.setattr(settings, "auth_mode", "both")
    monkeypatch.setattr(settings, "debug", True)
    monkeypatch.setattr(settings, "sms_webhook_url", "")
    r = client.post("/auth/send-otp", json={"phone": "9000000201"})
    assert r.status_code == 200 and "otp" in r.json()                    # demo: screen pe dikhta hai
    v = client.post("/auth/verify-otp", json={"phone": "9000000201", "otp": r.json()["otp"]})
    assert v.status_code == 200 and v.json()["role"] == "customer"
    assert client.post("/auth/send-otp", json={"phone": "9000000002"}).status_code == 403   # developer
    assert client.post("/auth/send-otp", json={"phone": "9000000001"}).status_code == 403   # owner
    assert log(client, "9000000002", "StrongPass1").status_code == 200   # PIN dono mode mein chalta hai
    monkeypatch.setattr(settings, "debug", False)
    assert client.post("/auth/send-otp", json={"phone": "9000000202"}).status_code == 503   # SMS nahi, debug nahi


def test_real_sms_hides_otp_and_allows_staff(client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.routers.auth._send_sms", lambda phone, msg: sent.append((phone, msg)))
    monkeypatch.setattr(settings, "auth_mode", "both")
    monkeypatch.setattr(settings, "sms_webhook_url", "http://sms.example")
    r = client.post("/auth/send-otp", json={"phone": "9000000203"})
    assert r.status_code == 200 and r.json() == {"sent": True}            # OTP response mein nahi
    otp = re.search(r"\d{6}", sent[0][1]).group()
    assert client.post("/auth/verify-otp", json={"phone": "9000000203", "otp": "000000"}).status_code == 400
    assert client.post("/auth/verify-otp", json={"phone": "9000000203", "otp": otp}).status_code == 200
    assert client.post("/auth/send-otp", json={"phone": "9000000002"}).status_code == 200   # asli SMS mein staff bhi ok


class _Resp:
    def __init__(self, data):
        self._d = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


def test_signup_and_reset_need_otp_when_sms_real(client, monkeypatch):
    sent = []
    monkeypatch.setattr("app.routers.auth._send_sms", lambda phone, msg: sent.append(msg))
    monkeypatch.setattr(settings, "sms_webhook_url", "http://sms.example")
    monkeypatch.setattr(settings, "auth_mode", "pin")               # pin mode mein bhi verify hota hai
    assert client.get("/auth/config").json()["verify_phone"] is True
    assert reg(client, "9000000301", "1234").status_code == 400     # OTP nahi diya
    assert client.post("/auth/send-otp", json={"phone": "9000000301"}).json() == {"sent": True}
    otp = re.search(r"\d{6}", sent[-1]).group()
    assert reg(client, "9000000301", "1234", otp="000000").status_code == 400
    assert reg(client, "9000000301", "1234", otp=otp).status_code == 200
    assert reg(client, "9000000301", "9999", otp=otp).status_code == 409     # pehle se registered
    assert client.post("/auth/verify-otp", json={"phone": "9000000301", "otp": otp}).status_code == 404   # OTP login pin mode mein band
    # staff ko OTP nahi, setup code
    assert reg(client, "9000000001", "OwnerPass99", setup_code="SETUP-123").status_code == 200
    # PIN bhool gaye: OTP se reset
    client.post("/auth/send-otp", json={"phone": "9000000301"})
    otp2 = re.search(r"\d{6}", sent[-1]).group()
    bad = client.post("/auth/reset-pin", json={"phone": "9000000301", "otp": "111111", "new_pin": "4321"})
    assert bad.status_code == 400
    ok = client.post("/auth/reset-pin", json={"phone": "9000000301", "otp": otp2, "new_pin": "4321"})
    assert ok.status_code == 200
    assert log(client, "9000000301", "4321").status_code == 200 and log(client, "9000000301", "1234").status_code == 401


def test_no_sms_means_no_verification_and_no_reset(client, monkeypatch):
    monkeypatch.setattr(settings, "sms_webhook_url", "")
    monkeypatch.setattr(settings, "fast2sms_api_key", "")
    assert client.get("/auth/config").json()["verify_phone"] is False
    assert client.post("/auth/reset-pin", json={"phone": "9000000301", "otp": "123456", "new_pin": "4321"}).status_code == 503


def test_daily_sms_limit(client, monkeypatch):
    monkeypatch.setattr("app.routers.auth._send_sms", lambda phone, msg: None)
    monkeypatch.setattr(settings, "sms_webhook_url", "http://sms.example")
    monkeypatch.setattr(settings, "sms_daily_limit", 2)
    auth_router._sms_sent.clear()
    assert client.post("/auth/send-otp", json={"phone": "9000000401"}).status_code == 200
    assert client.post("/auth/send-otp", json={"phone": "9000000402"}).status_code == 200
    assert client.post("/auth/send-otp", json={"phone": "9000000403"}).status_code == 429
    auth_router._sms_sent.clear()


def test_fast2sms_call(monkeypatch):
    calls = []

    def fake_post(url, **kw):
        calls.append((url, kw))
        return _Resp({"return": True, "request_id": "x", "message": ["ok"]})

    monkeypatch.setattr("httpx.post", fake_post)
    monkeypatch.setattr(settings, "fast2sms_api_key", "KEY123")
    auth_router._send_sms("9000000501", "Hardware Shop OTP: 123456")
    url, kw = calls[0]
    assert url.endswith("/dev/bulkV2") and kw["headers"]["authorization"] == "KEY123"
    assert kw["json"]["route"] == "q" and kw["json"]["numbers"] == "9000000501"
    monkeypatch.setattr("httpx.post", lambda url, **kw: _Resp({"return": False, "message": ["bad"]}))
    with pytest.raises(Exception) as e:
        auth_router._send_sms("9000000501", "x")
    assert getattr(e.value, "status_code", None) == 502