import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, select, text

from .config import settings
from .db import Base, SessionLocal, engine
from .models import Category
from .routers import admin, ai, auth, bills, dashboard, discounts, imports, products, requests

DEFAULT_CATEGORIES = ["Hardware", "Electrical", "Pipes", "Sanitary"]


@asynccontextmanager
async def lifespan(_: FastAPI):
    mask = lambda v: [x.strip()[-4:].rjust(10, "*") for x in v.split(",") if x.strip()]
    print("[roles] owner:", mask(settings.owner_phones), "developer:", mask(settings.developer_phones))
    Base.metadata.create_all(engine)
    # Purane database mein naye columns jodo (data safe rehta hai)
    wanted = {"users": {"pin_hash": "VARCHAR(200)"},
              "requests": {"gstin": "VARCHAR(15) DEFAULT ''", "bill_name": "VARCHAR(120) DEFAULT ''"},
              "request_items": {"mrp": "FLOAT DEFAULT 0", "discount_percent": "FLOAT DEFAULT 0",
                                "discount_label": "VARCHAR(60) DEFAULT ''"},
              "ai_logs": {"steps": "INTEGER DEFAULT 0", "model": "VARCHAR(60) DEFAULT ''"}}
    for table, cols in wanted.items():
        have = {c["name"] for c in inspect(engine).get_columns(table)}
        for name, ddl in cols.items():
            if name not in have:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
    with SessionLocal() as db:
        have = set(db.scalars(select(Category.name)))
        db.add_all(Category(name=n) for n in DEFAULT_CATEGORIES if n not in have)
        db.commit()
    yield


BASE = Path(__file__).resolve().parent.parent
_docs = {} if settings.enable_docs else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="Hardware Shop API", lifespan=lifespan, **_docs)


@app.middleware("http")
async def _catch_server_errors(request, call_next):
    """Koi andar ki galti ho to bhi CORS wala saaf jawab jaye, warna browser ise 'connect nahi hua' samajhta hai."""
    try:
        return await call_next(request)
    except Exception:
        logging.getLogger("app").exception("server error: %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Server mein dikkat aayi. Server wale terminal mein error dekho."}, status_code=500)


# CORS sirf tab chahiye jab app kisi aur jagah se chale (jaise flutter run). Online "same-origin" rakho.
_origins = [o.strip() for o in settings.allowed_origins.split(",") if o.strip() and o.strip() != "same-origin"]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router)
app.include_router(products.router)
app.include_router(requests.router)
app.include_router(ai.router)
app.include_router(bills.router)
app.include_router(discounts.router)
app.include_router(imports.router)
app.include_router(dashboard.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    return {"ok": True}


app.mount("/app", StaticFiles(directory=BASE / "static", html=True), name="web")   # purana halka web app (backup)

WEB_BUILD = BASE / "web_build"      # flutter build web ka output yahan rakho, to wahi site ban jaati hai
if (WEB_BUILD / "index.html").exists():
    app.mount("/", StaticFiles(directory=WEB_BUILD, html=True), name="site")
else:
    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/app/")