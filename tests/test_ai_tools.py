import json
import os

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true")

import pytest
from fastapi.testclient import TestClient

from app.ai import agent
from app.config import settings
from app.db import Base, engine
from app.main import app

USAGE = {"promptTokenCount": 10, "candidatesTokenCount": 5}


def g_text(t):
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": t}]}}], "usageMetadata": USAGE}


def g_calls(*calls):
    parts = [{"functionCall": {"name": n, "args": a}} for n, a in calls]
    return {"candidates": [{"content": {"role": "model", "parts": parts}}], "usageMetadata": USAGE}


def g_call(name, args):
    return g_calls((name, args))


def use_gemini(monkeypatch, script):
    calls, script = [], list(script)

    def fake(payload):
        calls.append(payload)
        return script.pop(0)

    monkeypatch.setattr("app.ai.agent._gemini_post", fake)
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test")
    return calls


def ask(client, headers, msg="hi"):
    return client.post("/ai/chat", json={"messages": [{"role": "user", "content": msg}]}, headers=headers)


def seen(calls, i):
    """Model ko jo tool ka jawab gaya (i-th call mein, aakhri turn)."""
    return json.dumps(calls[i]["contents"][-1], ensure_ascii=False)


def names(calls):
    return {d["name"] for d in calls[0]["tools"][0]["functionDeclarations"]}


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


def test_customer_new_read_tools(client, monkeypatch):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    client.post("/products", json={"name": "CPVC Pipe", "category_id": 3, "price": 100, "stock_qty": 10}, headers=owner)
    client.post("/discounts", json={"kind": "public", "name": "Diwali Sale", "percent": 10}, headers=owner)

    calls = use_gemini(monkeypatch, [g_calls(("list_categories", {}), ("get_offers", {}), ("shop_info", {})), g_text("ok")])
    assert ask(client, cust).status_code == 200
    t = names(calls)
    assert {"list_categories", "browse_products", "get_offers", "shop_info", "get_request", "cancel_request"} <= t
    assert not t & {"get_discounts", "create_discount", "find_customer", "sales_summary", "create_bill",
                    "inventory_overview", "stock_status", "set_discount_active"}
    out = seen(calls, 1)
    assert "Pipes" in out and "Diwali Sale" in out and "Hardware Shop" in out      # teen tool ek hi turn mein

    calls = use_gemini(monkeypatch, [g_call("browse_products", {"category": "pipes"}), g_text("ok")])
    ask(client, cust)
    out = seen(calls, 1)
    assert "CPVC Pipe" in out and "90.0" in out                                    # sale ke baad your_price
    calls = use_gemini(monkeypatch, [g_call("browse_products", {"category": "nahi-hai"}), g_text("ok")])
    ask(client, cust)
    assert "Options" in seen(calls, 1)


def test_private_discounts_not_reachable_by_customer_ai(client, monkeypatch):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    cid = client.get("/auth/me", headers=cust).json()["id"]
    client.post("/discounts", json={"kind": "customer", "name": "Ramesh regular", "percent": 33, "customer_id": cid}, headers=owner)
    for tool_name, args in (("get_discounts", {}), ("find_customer", {"query": "9000"}),
                            ("create_discount", {"kind": "public", "name": "x", "percent": 50})):
        calls = use_gemini(monkeypatch, [g_call(tool_name, args), g_text("nahi ho sakta")])
        r = ask(client, cust).json()
        out = seen(calls, 1)
        assert "error" in out and "Ramesh" not in out and "33" not in out and r["pending"] == []


def test_owner_tools(client, monkeypatch):
    owner = login(client, "9000000001")
    cust = login(client, "9000000003")

    calls = use_gemini(monkeypatch, [g_calls(("sales_summary", {"period": "7d"}), ("inventory_overview", {}),
                                             ("stock_status", {"status": "all"}), ("get_discounts", {})), g_text("ok")])
    ask(client, owner)
    out = seen(calls, 1)
    assert "revenue" in out and "stock_value" in out and "CPVC Pipe" in out and "Ramesh regular" in out
    assert {"get_discounts", "create_discount", "find_customer", "create_bill", "inventory_overview"} <= names(calls)

    # sale discount: proposal -> confirm
    calls = use_gemini(monkeypatch, [g_call("create_discount", {"kind": "public", "name": "Holi Sale", "percent": 5, "category": "Pipes"}),
                                     g_text("Confirm dabao")])
    r = ask(client, owner).json()
    assert len(r["pending"]) == 1 and "sabhi customers ko dikhega" in r["pending"][0]["summary"]
    assert "Holi Sale" not in str(client.get("/discounts", headers=owner).json())        # confirm se pehle kuch nahi
    assert client.post(f"/ai/confirm/{r['pending'][0]['id']}", headers=owner).status_code == 200
    holi = next(d for d in client.get("/discounts", headers=owner).json() if d["name"] == "Holi Sale")
    assert holi["scope"] == "category" and holi["kind"] == "public"

    # khaas discount: customer dhundo, phir proposal
    cid = client.get("/auth/me", headers=cust).json()["id"]
    calls = use_gemini(monkeypatch, [g_call("find_customer", {"query": "9000000003"}),
                                     g_call("create_discount", {"kind": "customer", "name": "Rahul", "percent": 12, "customer_id": cid}),
                                     g_text("Confirm dabao")])
    r = ask(client, owner).json()
    assert str(cid) in seen(calls, 1) and "sirf aapko dikhega" in r["pending"][0]["summary"]
    # discount band karna
    calls = use_gemini(monkeypatch, [g_call("set_discount_active", {"discount_id": holi["id"], "active": False}), g_text("ok")])
    r = ask(client, owner).json()
    assert client.post(f"/ai/confirm/{r['pending'][0]['id']}", headers=owner).status_code == 200
    assert next(d for d in client.get("/discounts", headers=owner).json() if d["id"] == holi["id"])["is_active"] is False

    # bill banana
    pid = client.get("/products?query=CPVC", headers=owner).json()[0]["id"]
    rid = client.post("/requests", headers=cust, json={"items": [{"product_id": pid, "qty": 1}]}).json()["id"]
    calls = use_gemini(monkeypatch, [g_call("create_bill", {"request_id": rid}), g_text("ok")])
    assert ask(client, owner).json()["pending"] == []
    assert "accepted" in seen(calls, 1)                                          # pending ka bill nahi banta
    client.patch(f"/requests/{rid}/status", json={"status": "accepted"}, headers=owner)
    calls = use_gemini(monkeypatch, [g_call("create_bill", {"request_id": rid}), g_text("ok")])
    r = ask(client, owner).json()
    assert client.post(f"/ai/confirm/{r['pending'][0]['id']}", headers=owner).status_code == 200
    assert client.get(f"/bills/request/{rid}", headers=owner).status_code == 200


def test_customer_cancel_request_via_ai(client, monkeypatch):
    owner, cust, other = login(client, "9000000001"), login(client, "9000000003"), login(client, "9000000004")
    pid = client.get("/products?query=CPVC", headers=owner).json()[0]["id"]
    rid = client.post("/requests", headers=cust, json={"items": [{"product_id": pid, "qty": 1}]}).json()["id"]
    use_gemini(monkeypatch, [g_calls(("get_request", {"request_id": rid})), g_text("ok")])
    assert ask(client, other).json()["pending"] == []                              # dusre ki request nahi dikhti
    calls = use_gemini(monkeypatch, [g_call("get_request", {"request_id": rid}), g_text("ok")])
    ask(client, other)
    assert "error" in seen(calls, 1)
    calls = use_gemini(monkeypatch, [g_call("cancel_request", {"request_id": rid}), g_text("Confirm dabao")])
    r = ask(client, cust).json()
    assert client.get(f"/requests/{rid}", headers=cust).json()["status"] == "pending"
    assert client.post(f"/ai/confirm/{r['pending'][0]['id']}", headers=cust).status_code == 200
    assert client.get(f"/requests/{rid}", headers=cust).json()["status"] == "cancelled"


def test_developer_tools_and_log_fields(client, monkeypatch):
    dev = login(client, "9000000002")
    calls = use_gemini(monkeypatch, [g_calls(("get_ai_usage", {}), ("get_ai_errors", {})), g_text("ok")])
    ask(client, dev)
    assert {"get_ai_usage", "get_ai_errors", "list_users"} == names(calls)
    assert "avg_latency_ms" in seen(calls, 1)
    row = client.get("/ai/logs", headers=dev).json()[0]
    assert row["steps"] == 2 and "model" in row


def test_thinking_level_is_sent(client, monkeypatch):
    monkeypatch.setattr(settings, "gemini_thinking", "low")
    calls = use_gemini(monkeypatch, [g_text("hi")])
    ask(client, login(client, "9000000003"))
    assert calls[0]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "LOW"}
    monkeypatch.setattr(settings, "gemini_thinking", "")
    calls = use_gemini(monkeypatch, [g_text("hi")])
    ask(client, login(client, "9000000003"))
    assert "thinkingConfig" not in calls[0]["generationConfig"]


class _R:
    def __init__(self, code, data=None, text=""):
        self.status_code, self._d, self.text = code, data or {}, text

    def json(self):
        return self._d


def test_gemini_post_retry_rules(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "k")
    monkeypatch.setattr("time.sleep", lambda s: None)
    sent = []

    def post(script):
        def fake(url, json=None, headers=None, timeout=None):
            sent.append(json)
            return script.pop(0)
        monkeypatch.setattr("httpx.post", fake)

    # model thinking level na le to bina uske dobara
    post([_R(400, text="Unsupported thinking level"), _R(200, {"ok": 1})])
    gc = {"maxOutputTokens": 10, "thinkingConfig": {"thinkingLevel": "LOW"}}
    assert agent._gemini_post({"generationConfig": gc}) == {"ok": 1}
    assert "thinkingConfig" in sent[0]["generationConfig"] and "thinkingConfig" not in sent[1]["generationConfig"]
    # per-minute limit: ek baar dobara
    sent.clear()
    post([_R(429, text="rate limit"), _R(200, {"ok": 2})])
    assert agent._gemini_post({"generationConfig": {}}) == {"ok": 2} and len(sent) == 2
    # din ki limit: turant haar
    sent.clear()
    post([_R(429, text='{"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}')])
    with pytest.raises(RuntimeError, match="429"):
        agent._gemini_post({"generationConfig": {}})
    assert len(sent) == 1