import os

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true")

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.importer import BadFile, parse_csv
from app.main import app

CSV = ("name,brand,category,size,unit,price,stock,low_stock_limit,description\n"
       'CPVC Elbow,Astral,Pipes,3/4 inch,pcs,"₹1,045",100,20,\n'
       "Wire,Havells,electrical,90 m,Coil,1850,10,,FR wire\n"
       "Tap,Jaquar,Sanitary,,,650,,,\n")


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


def imp(client, who, text, dry=False, update=True):
    return client.post("/imports/products", json={"csv": text, "dry_run": dry, "update_existing": update}, headers=who)


def products(client, who):
    return {p["name"]: p for p in client.get("/products?limit=100", headers=who).json()}


def test_parser_pure():
    rows, errors = parse_csv("\ufeffNaam;Category;MRP;Qty\nBolt;Hardware;₹5.50;12\n;Hardware;5;1\nNut;Hardware;abc;1\n")
    assert [r["name"] for r in rows] == ["Bolt"] and rows[0]["price"] == 5.5 and rows[0]["stock"] == 12
    assert [e["row"] for e in errors] == [3, 4]                                 # sahi line numbers
    rows, _ = parse_csv("name\tcategory\tprice\nA\tPipes\t10\n\n\nB\tPipes\t20\n")      # Excel se copy: tab
    assert [r["name"] for r in rows] == ["A", "B"]
    for bad in ("", "name,price\nA,1\n", "name,category,price\n"):
        with pytest.raises(BadFile):
            parse_csv(bad)
    _, errs = parse_csv("name,category,price,stock,unit\nA,Pipes,0,1,piece\nB,Pipes,5,-1,piece\nC,Pipes,5,1.5,piece\nD,Pipes,5,1,xyz\n")
    assert len(errs) == 4


def test_template_and_permissions(client):
    owner, cust = login(client, "9000000001"), login(client, "9000000003")
    t = client.get("/imports/products/template", headers=owner).json()
    assert t["csv"].startswith("name,brand,category") and t["columns"]["zaroori"] == ["name", "category", "price"]
    assert client.get("/imports/products/template", headers=cust).status_code == 403
    assert imp(client, cust, CSV).status_code == 403
    assert imp(client, owner, "name,price\nA,1").status_code == 400                 # category column nahi


def test_dry_run_saves_nothing_then_import(client):
    owner = login(client, "9000000001")
    r = imp(client, owner, CSV, dry=True).json()
    assert (r["dry_run"], r["created"], r["updated"], r["skipped"], r["total"]) == (True, 3, 0, 0, 3)
    assert len(r["preview"]) == 3 and r["preview"][0]["action"] == "naya"
    assert products(client, owner) == {}                                          # kuch save nahi hua
    r = imp(client, owner, CSV).json()
    assert (r["created"], r["updated"]) == (3, 0)
    p = products(client, owner)
    assert p["CPVC Elbow"]["price"] == 1045 and p["CPVC Elbow"]["unit"] == "piece" and p["CPVC Elbow"]["low_stock_limit"] == 20
    assert p["Wire"]["unit"] == "coil" and p["Wire"]["low_stock_limit"] == 5 and p["Wire"]["category_id"] == 2
    assert p["Tap"]["stock_qty"] == 0 and p["Tap"]["category_id"] == 4


def test_update_existing_rules(client):
    owner, dev = login(client, "9000000001"), login(client, "9000000002")
    again = ("name,brand,category,size,price,stock\nCPVC Elbow,astral,pipes,3/4 INCH,50,40\n"
             "Wire,Havells,Electrical,90 m,1900,\nTap,Jaquar,Sanitary,,700,\n")
    r = imp(client, owner, again).json()
    assert (r["created"], r["updated"], r["skipped"]) == (0, 3, 0)
    p = products(client, owner)
    assert len(p) == 3 and p["CPVC Elbow"]["price"] == 50 and p["CPVC Elbow"]["stock_qty"] == 40
    assert p["Wire"]["price"] == 1900 and p["Wire"]["stock_qty"] == 10             # khali stock = purana rehta hai
    r = imp(client, owner, again, update=False).json()
    assert (r["created"], r["updated"], r["skipped"]) == (0, 0, 3) and "pehle se hai" in r["errors"][0]["message"]
    # sirf preview mein bhi update nahi hota
    imp(client, owner, "name,brand,category,size,price,stock\nCPVC Elbow,Astral,Pipes,3/4 inch,999,1\n", dry=True)
    assert products(client, owner)["CPVC Elbow"]["price"] == 50
    # chhupaya hua product wapas aa jaata hai
    pid = products(client, owner)["Tap"]["id"]
    client.delete(f"/products/{pid}", headers=owner)
    imp(client, owner, "name,brand,category,size,price\nTap,Jaquar,Sanitary,,700\n")
    assert products(client, owner)["Tap"]["is_active"] is True
    # developer bhi import kar sakta hai, audit mein dikhta hai
    assert imp(client, dev, "name,category,price\nBolt,Hardware,5\n").json()["created"] == 1
    logs = client.get("/admin/audit-logs?limit=100", headers=dev).json()
    assert any(x["action"] == "import" and x["detail"].get("created") == 1 for x in logs)


def test_bad_rows_are_reported_good_rows_still_import(client):
    owner = login(client, "9000000001")
    bad = ("Name,Category,Price,Stock,Unit\n"
           "Good Item,Pipes,10,5,kg\n"
           ",Pipes,10,5,kg\n"
           "No Cat,Plumbing,10,5,kg\n"
           "Bad Price,Pipes,abc,5,kg\n"
           "Bad Stock,Pipes,10,-2,kg\n"
           "Bad Unit,Pipes,10,5,gallon\n")
    r = imp(client, owner, bad).json()
    assert (r["created"], r["skipped"], r["total"]) == (1, 5, 6)
    assert [e["row"] for e in r["errors"]] == [3, 4, 5, 6, 7]
    assert "Options" in r["errors"][1]["message"]
    assert "Good Item" in products(client, owner) and "No Cat" not in products(client, owner)


def test_too_many_rows(client):
    owner = login(client, "9000000001")
    big = "name,category,price\n" + "".join(f"P{i},Pipes,10\n" for i in range(2001))
    assert imp(client, owner, big, dry=True).status_code == 400