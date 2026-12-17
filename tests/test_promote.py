import os

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true")

from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


def _login(c, phone):
    otp = c.post("/auth/send-otp", json={"phone": phone}).json()["otp"]
    r = c.post("/auth/verify-otp", json={"phone": phone, "otp": otp}).json()
    return {"Authorization": f"Bearer {r['access_token']}"}, r["role"]


def _uid(c, dev, phone):
    return next(u["id"] for u in c.get("/admin/users", headers=dev).json() if u["phone"] == phone)


def test_developer_is_fixed():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:
        dev, role = _login(c, "9000000002")
        assert role == "developer"
        # apna role nahi badal sakta
        assert c.patch(f"/admin/users/{_uid(c, dev, '9000000002')}/role", json={"role": "owner"}, headers=dev).status_code == 403
        # kisi ko developer nahi bana sakta
        _login(c, "9000000055")
        cid = _uid(c, dev, "9000000055")
        assert c.patch(f"/admin/users/{cid}/role", json={"role": "developer"}, headers=dev).status_code == 403
        # customer <-> owner badal sakta hai
        assert c.patch(f"/admin/users/{cid}/role", json={"role": "owner"}, headers=dev).json()["role"] == "owner"
        assert c.patch(f"/admin/users/{cid}/role", json={"role": "customer"}, headers=dev).json()["role"] == "customer"


def test_switch_not_undone_by_env():
    with TestClient(app) as c:
        _, role = _login(c, "9000000001")
        assert role == "owner"                      # env se pehli baar owner
        dev, _ = _login(c, "9000000002")
        oid = _uid(c, dev, "9000000001")
        c.patch(f"/admin/users/{oid}/role", json={"role": "customer"}, headers=dev)
        assert _login(c, "9000000001")[1] == "customer"   # dobara login par wapas owner nahi banta
    Base.metadata.drop_all(engine)