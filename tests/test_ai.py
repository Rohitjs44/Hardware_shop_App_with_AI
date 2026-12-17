import json
import os

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true")

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import Base, engine
from app.main import app


class Blk:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def text(t):
    return Blk(type="text", text=t)


def tool(i, name, inp):
    return Blk(type="tool_use", id=i, name=name, input=inp)


class Resp:
    def __init__(self, content, stop):
        self.content, self.stop_reason = content, stop
        self.usage = Blk(input_tokens=10, output_tokens=5)


class FakeClient:
    """Asli Claude ki jagah: pehle se likhe jawab deta hai, internet ya key nahi chahiye."""
    def __init__(self, script):
        self.script, self.calls, self.messages = list(script), [], self

    def create(self, **kw):
        self.calls.append(kw)
        return self.script.pop(0)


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


def use(monkeypatch, script):
    fake = FakeClient(script)
    monkeypatch.setattr("app.ai.agent._client", lambda: fake)
    monkeypatch.setattr(settings, "ai_provider", "claude")
    monkeypatch.setattr(settings, "anthropic_api_key", "test")
    return fake


def use_gemini(monkeypatch, script):
    """Asli Gemini ki jagah: pehle se likhe jawab, aur jo payload bheja gaya wo record hota hai."""
    calls, script = [], list(script)

    def fake(payload):
        calls.append(payload)
        return script.pop(0)

    monkeypatch.setattr("app.ai.agent._gemini_post", fake)
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test")
    return calls


USAGE = {"promptTokenCount": 10, "candidatesTokenCount": 5}


def g_text(t):
    return {"candidates": [{"content": {"role": "model", "parts": [{"text": t}]}}], "usageMetadata": USAGE}


def g_call(name, args):
    return {"candidates": [{"content": {"role": "model", "parts": [{"functionCall": {"name": name, "args": args}}]}}],
            "usageMetadata": USAGE}


def ask(client, headers, msg):
    return client.post("/ai/chat", json={"messages": [{"role": "user", "content": msg}]}, headers=headers)


def test_no_key_means_ai_off(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert ask(client, login(client, "9000000003"), "hi").status_code == 503


def test_customer_tools_and_search(client, monkeypatch):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    client.post("/products", json={"name": "CPVC Elbow", "category_id": 3, "price": 45, "stock_qty": 9}, headers=owner)
    fake = use(monkeypatch, [Resp([tool("t1", "search_products", {"query": "elbow"})], "tool_use"),
                             Resp([text("Elbow ₹45 mein hai")], "end_turn")])
    r = ask(client, cust, "elbow chahiye")
    assert r.status_code == 200 and "Elbow" in r.json()["reply"]
    names = {t["name"] for t in fake.calls[0]["tools"]}
    assert "search_products" in names and "create_request" in names
    assert not names & {"add_product", "update_price", "update_stock", "update_request_status"}
    assert "CPVC Elbow" in json.dumps(fake.calls[1]["messages"][-1]["content"], ensure_ascii=False)


def test_customer_cannot_use_owner_tool(client, monkeypatch):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    pid = client.get("/products?query=elbow", headers=cust).json()[0]["id"]
    use(monkeypatch, [Resp([tool("t1", "update_price", {"product_id": pid, "price": 1})], "tool_use"),
                      Resp([text("Ye mere bas ka nahi")], "end_turn")])
    r = ask(client, cust, "price 1 kar do").json()
    assert r["pending"] == []
    assert client.get(f"/products/{pid}", headers=owner).json()["price"] == 45


def test_write_needs_confirmation(client, monkeypatch):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    pid = client.get("/products?query=elbow", headers=owner).json()[0]["id"]
    use(monkeypatch, [Resp([tool("t1", "update_price", {"product_id": pid, "price": 60})], "tool_use"),
                      Resp([text("Confirm dabao")], "end_turn")])
    r = ask(client, owner, "elbow ka price 60 kar do").json()
    assert len(r["pending"]) == 1
    assert client.get(f"/products/{pid}", headers=owner).json()["price"] == 45     # abhi badla nahi
    aid = r["pending"][0]["id"]
    assert client.post(f"/ai/confirm/{aid}", headers=cust).status_code == 404       # dusre ka action nahi
    assert client.post(f"/ai/confirm/{aid}", headers=owner).status_code == 200
    assert client.get(f"/products/{pid}", headers=owner).json()["price"] == 60
    assert client.post(f"/ai/confirm/{aid}", headers=owner).status_code == 400      # dobara nahi


def test_cancel_and_customer_request_flow(client, monkeypatch):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    pid = client.get("/products?query=elbow", headers=cust).json()[0]["id"]
    use(monkeypatch, [Resp([tool("t1", "create_request", {"items": [{"product_id": pid, "qty": 2}]})], "tool_use"),
                      Resp([text("Request ka proposal ban gaya")], "end_turn")])
    r = ask(client, cust, "2 elbow request bhejo").json()
    aid = r["pending"][0]["id"]
    assert client.get("/requests/mine", headers=cust).json() == []                  # confirm se pehle kuch nahi
    assert client.post(f"/ai/confirm/{aid}", headers=cust).status_code == 200
    assert len(client.get("/requests/mine", headers=cust).json()) == 1
    use(monkeypatch, [Resp([tool("t2", "create_request", {"items": [{"product_id": pid, "qty": 1}]})], "tool_use"),
                      Resp([text("ok")], "end_turn")])
    aid2 = ask(client, cust, "ek aur").json()["pending"][0]["id"]
    assert client.post(f"/ai/cancel/{aid2}", headers=cust).status_code == 200
    assert client.post(f"/ai/confirm/{aid2}", headers=cust).status_code == 400


def test_logs_only_for_developer(client, monkeypatch):
    dev, cust = login(client, "9000000002"), login(client, "9000000003")
    assert client.get("/ai/logs", headers=cust).status_code == 403
    rows = client.get("/ai/logs", headers=dev).json()
    assert len(rows) >= 1 and rows[0]["input_tokens"] >= 0


def test_gemini_role_tools_and_confirmation(client, monkeypatch):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    pid = client.get("/products?query=elbow", headers=owner).json()[0]["id"]
    before = client.get(f"/products/{pid}", headers=owner).json()["price"]

    # customer: owner wala tool maange to kuch nahi hota, aur uski tool-list mein owner tools hain hi nahi
    calls = use_gemini(monkeypatch, [g_call("update_price", {"product_id": pid, "price": 1}), g_text("Ye mere bas ka nahi")])
    r = ask(client, cust, "price 1 kar do").json()
    assert r["pending"] == [] and client.get(f"/products/{pid}", headers=owner).json()["price"] == before
    decls = {d["name"]: d for d in calls[0]["tools"][0]["functionDeclarations"]}
    assert "search_products" in decls and "add_product" not in decls and "update_price" not in decls
    assert "parameters" not in decls["get_my_requests"]          # Gemini khali parameters nahi leta

    # owner: write sirf proposal banta hai, confirm ke baad hi badalta hai
    calls = use_gemini(monkeypatch, [g_call("update_price", {"product_id": pid, "price": 70}), g_text("Confirm dabao")])
    r = ask(client, owner, "elbow ka price 70 kar do").json()
    assert len(r["pending"]) == 1 and r["reply"] == "Confirm dabao"
    assert client.get(f"/products/{pid}", headers=owner).json()["price"] == before
    assert "functionResponse" in json.dumps(calls[1]["contents"][-1])
    aid = r["pending"][0]["id"]
    assert client.post(f"/ai/confirm/{aid}", headers=cust).status_code == 404
    assert client.post(f"/ai/confirm/{aid}", headers=owner).status_code == 200
    assert client.get(f"/products/{pid}", headers=owner).json()["price"] == 70


def test_gemini_error_is_logged_not_crashed(client, monkeypatch):
    def boom(payload):
        raise RuntimeError("Gemini error 429: quota")

    monkeypatch.setattr("app.ai.agent._gemini_post", boom)
    monkeypatch.setattr(settings, "ai_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "test")
    r = ask(client, login(client, "9000000003"), "hi")
    assert r.status_code == 200 and "load" in r.json()["reply"]
    dev = login(client, "9000000002")
    assert "429" in client.get("/ai/logs", headers=dev).json()[0]["error"]