import os

os.environ.update(DATABASE_URL="sqlite:///./test.db", OWNER_PHONES="9000000001",
                  DEVELOPER_PHONES="9000000002", DEBUG="true")

from fastapi.testclient import TestClient

from app.main import app


def test_web_app_served():
    with TestClient(app) as c:
        r = c.get("/app/")
        assert r.status_code == 200 and "Hardware Shop" in r.text
        assert c.get("/").status_code == 200      # / se /app/ par redirect
