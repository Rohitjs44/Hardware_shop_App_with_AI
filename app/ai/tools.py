"""AI ke tools. Har role ko alag list milti hai. User ki pehchan hamesha token se aati hai (user),
AI se kabhi nahi, isliye customer kisi dusre ka data nahi dekh sakta."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..models import AiLog, Category, Discount, Product, Request as ShopRequest, RequestStatus, Role, User
from ..pricing import active_discounts, best_discount, net_price
from ..routers import bills as B
from ..routers import dashboard as D
from ..routers import discounts as DS
from ..routers import products as P
from ..routers import requests as R
from ..routers.bills import BillIn
from ..routers.discounts import DiscountIn, DiscountPatch
from ..schemas import PriceUpdate, ProductIn, StockUpdate
from ..schemas_requests import RequestIn, RequestItemIn, StatusUpdate


class ToolError(Exception):
    """Aisi galti jo AI ko batayi jaati hai taaki wo user ko sahi jawab de."""


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    run: Callable[[Session, User, dict], Any]
    summarize: Callable[[Session, User, dict], str] | None = None   # sirf write tools mein

    @property
    def write(self) -> bool:
        return self.summarize is not None


# ---------- helpers ----------
def _call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except HTTPException as e:
        raise ToolError(str(e.detail))


def _body(model, **kw):
    try:
        return model(**kw)
    except ValidationError:
        raise ToolError("Input galat hai (price, qty ya status check karo)")


def _int(a: dict, key: str) -> int:
    try:
        return int(a[key])
    except (KeyError, TypeError, ValueError):
        raise ToolError(f"'{key}' ek number hona chahiye")


def _num(a: dict, key: str) -> float:
    try:
        return float(a[key])
    except (KeyError, TypeError, ValueError):
        raise ToolError(f"'{key}' ek number hona chahiye")


def _product(db: Session, pid: int, active_only: bool = True) -> Product:
    p = db.get(Product, pid)
    if not p or (active_only and not p.is_active):
        raise ToolError("Product nahi mila")
    return p


def _pdict(p: Product) -> dict:
    return {"id": p.id, "name": p.name, "brand": p.brand, "size": p.size, "unit": p.unit.value,
            "price": p.price, "stock_qty": p.stock_qty}


def obj(props: dict, required: list | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


# ---------- read tools (seedha chalte hain) ----------
def _with_prices(db, user, rows):
    """Product ke saath is user ka final price (sale ya uska apna discount, jo zyada ho)."""
    discs = active_discounts(db)
    out = []
    for p in rows:
        pct, _ = best_discount(discs, p, user.id)
        out.append({**_pdict(p), "your_price": net_price(p.price, pct), "discount_percent": pct})
    return out


def _search(db, user, a):
    words = [w for w in str(a.get("query", "")).split() if w][:6]
    if not words:
        return []
    base = select(Product).where(Product.is_active.is_(True))

    def match(w):
        like = f"%{w}%"
        return or_(Product.name.ilike(like), Product.brand.ilike(like),
                   Product.description.ilike(like), Product.size.ilike(like))

    rows = db.scalars(base.where(*[match(w) for w in words]).limit(10)).all()
    if not rows:
        rows = db.scalars(base.where(or_(*[match(w) for w in words])).limit(10)).all()
    return _with_prices(db, user, rows)


def _check_stock(db, user, a):
    p = _product(db, _int(a, "product_id"))
    return {"id": p.id, "name": p.name, "stock_qty": p.stock_qty, "in_stock": p.stock_qty > 0}


def _my_requests(db, user, a):
    stmt = select(ShopRequest).where(ShopRequest.customer_id == user.id).order_by(ShopRequest.id.desc()).limit(10)
    return [R.to_out(r).model_dump(mode="json") for r in db.scalars(stmt)]


def _list_requests(db, user, a):
    try:
        status = RequestStatus(str(a.get("status", "pending")))
    except ValueError:
        raise ToolError("status galat hai")
    stmt = select(ShopRequest).where(ShopRequest.status == status).order_by(ShopRequest.id.desc()).limit(20)
    return [R.to_out(r).model_dump(mode="json") for r in db.scalars(stmt)]


def _low_stock(db, user, a):
    stmt = select(Product).where(Product.is_active.is_(True), Product.stock_qty <= Product.low_stock_limit).limit(30)
    return [{**_pdict(p), "low_stock_limit": p.low_stock_limit} for p in db.scalars(stmt)]


def _sales(db, user, a):
    period = {"24h": "today"}.get(str(a.get("period", "7d")), str(a.get("period", "7d")))
    if period not in D.PERIODS:
        raise ToolError("period galat hai (today, 7d, 30d ya 90d)")
    d = _call(D.sales_dashboard, period, db=db, _=user)
    return {k: d[k] for k in ("period", "revenue", "orders", "avg_order", "in_progress_value", "status_counts", "top_products")}


def _ai_usage(db, user, a):
    days = min(max(int(a.get("days", 7) or 7), 1), 90)
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = [r for r in db.scalars(select(AiLog).order_by(AiLog.id.desc()).limit(5000))
            if (r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)) >= since]
    n = len(rows) or 1
    return {"days": days, "calls": len(rows), "input_tokens": sum(r.input_tokens for r in rows),
            "output_tokens": sum(r.output_tokens for r in rows), "errors": sum(1 for r in rows if r.error),
            "avg_latency_ms": sum(r.latency_ms for r in rows) // n, "avg_steps": round(sum(r.steps for r in rows) / n, 1),
            "slowest_ms": max((r.latency_ms for r in rows), default=0)}


def _list_users(db, user, a):
    stmt = select(User).order_by(User.id).limit(100)
    role = a.get("role")
    if role:
        try:
            stmt = select(User).where(User.role == Role(role)).order_by(User.id).limit(100)
        except ValueError:
            raise ToolError("role galat hai")
    return [{"id": u.id, "phone": u.phone, "name": u.name, "role": u.role.value} for u in db.scalars(stmt)]


def _category(db, name) -> Category:
    cats = db.scalars(select(Category)).all()
    c = next((c for c in cats if c.name.lower() == str(name or "").strip().lower()), None)
    if not c:
        raise ToolError("Category galat hai. Options: " + ", ".join(x.name for x in cats))
    return c


def _list_categories(db, user, a):
    counts = Counter(p.category_id for p in db.scalars(select(Product).where(Product.is_active.is_(True))))
    return [{"name": c.name, "products": counts.get(c.id, 0)} for c in db.scalars(select(Category).order_by(Category.name))]


def _browse(db, user, a):
    cat = _category(db, a.get("category"))
    stmt = select(Product).where(Product.is_active.is_(True), Product.category_id == cat.id)
    if a.get("only_in_stock"):
        stmt = stmt.where(Product.stock_qty > 0)
    try:
        limit = min(max(int(a.get("limit") or 15), 1), 30)
    except (TypeError, ValueError):
        limit = 15
    return _with_prices(db, user, db.scalars(stmt.order_by(Product.name).limit(limit)).all())


def _offers(db, user, a):
    return _call(DS.public_offers, db=db, _=user)


def _shop_info(db, user, a):
    s = B._shop(db)
    return {k: getattr(s, k) for k in ("name", "address", "phone", "gstin", "footer")}


def _get_request(db, user, a):
    r = _call(R._get, db, _int(a, "request_id"), user)       # customer ko sirf apni request milti hai
    return R.to_out(r).model_dump(mode="json")


def _customer_requests(db, user, a):
    stmt = select(ShopRequest).where(ShopRequest.customer_id == _int(a, "customer_id")).order_by(ShopRequest.id.desc()).limit(10)
    return [R.to_out(r).model_dump(mode="json") for r in db.scalars(stmt)]


def _find_customer(db, user, a):
    return _call(DS.customer_search, str(a.get("query", "")), db=db, _=user)


def _get_discounts(db, user, a):
    return _call(DS.list_discounts, db=db, _=user)


def _inventory(db, user, a):
    return _call(D.product_dashboard, db=db, _=user)


def _stock_status(db, user, a):
    return _call(D.availability_list, str(a.get("status", "all")), str(a.get("query", "")), db=db, _=user)[:30]


def _ai_errors(db, user, a):
    rows = db.scalars(select(AiLog).where(AiLog.error != "").order_by(AiLog.id.desc()).limit(10))
    return [{"id": r.id, "role": r.role, "error": r.error[:200], "latency_ms": r.latency_ms} for r in rows]


# ---------- write tools (summarize pehle, run tabhi jab user Confirm kare) ----------
def _req_items(a):
    raw = a.get("items")
    if not isinstance(raw, list) or not raw:
        raise ToolError("items ki list chahiye")
    items = []
    for it in raw:
        if not isinstance(it, dict):
            raise ToolError("items galat format mein hain")
        qty = _int(it, "qty")
        if qty < 1:
            raise ToolError("qty kam se kam 1 honi chahiye")
        items.append((_int(it, "product_id"), qty))
    return items


def _create_request_summary(db, user, a):
    lines, total = [], 0.0
    discs = active_discounts(db)
    for pid, qty in _req_items(a):
        p = _product(db, pid)
        if qty > p.stock_qty:
            raise ToolError(f"{p.name}: sirf {p.stock_qty} stock mein hai")
        lines.append(f"{p.name} x {qty}")
        total += net_price(p.price, best_discount(discs, p, user.id)[0]) * qty
    return f"Shop ko request bhejni hai: {', '.join(lines)}. Total ₹{total:g}"


def _create_request_run(db, user, a):
    body = _body(RequestIn, note=str(a.get("note", ""))[:500],
                 items=[RequestItemIn(product_id=p, qty=q) for p, q in _req_items(a)])
    return _call(R.create_request, body, db=db, user=user).model_dump(mode="json")


def _product_in(db, a):
    cat = str(a.get("category", "")).strip().lower()
    cats = db.scalars(select(Category)).all()
    match = next((c for c in cats if c.name.lower() == cat), None)
    if not match:
        raise ToolError("Category galat hai. Options: " + ", ".join(c.name for c in cats))
    return _body(ProductIn, name=str(a.get("name", "")).strip(), brand=str(a.get("brand", "")).strip(),
                 category_id=match.id, size=str(a.get("size", "")).strip(), unit=a.get("unit", "piece"),
                 price=a.get("price"), stock_qty=a.get("stock_qty", 0), low_stock_limit=a.get("low_stock_limit", 5))


def _add_product_summary(db, user, a):
    p = _product_in(db, a)
    return f"Naya product add karna hai: {p.name} ({p.brand} {p.size}".strip() + f"), ₹{p.price:g}/{p.unit.value}, stock {p.stock_qty}"


def _add_product_run(db, user, a):
    return _pdict(_call(P.create_product, _product_in(db, a), db=db, user=user))


def _price_summary(db, user, a):
    p = _product(db, _int(a, "product_id"), active_only=False)
    new = _num(a, "price")
    if new <= 0:
        raise ToolError("price 0 se zyada hona chahiye")
    return f"{p.name}: price ₹{p.price:g} se ₹{new:g} karna hai"


def _price_run(db, user, a):
    body = _body(PriceUpdate, price=a.get("price"))
    return _pdict(_call(P.update_price, _int(a, "product_id"), body, db=db, user=user))


def _stock_summary(db, user, a):
    p = _product(db, _int(a, "product_id"), active_only=False)
    new = _int(a, "stock_qty")
    if new < 0:
        raise ToolError("stock negative nahi ho sakta")
    return f"{p.name}: stock {p.stock_qty} se {new} karna hai"


def _stock_run(db, user, a):
    body = _body(StockUpdate, stock_qty=a.get("stock_qty"))
    return _pdict(_call(P.update_stock, _int(a, "product_id"), body, db=db, user=user))


def _status_summary(db, user, a):
    r = db.get(ShopRequest, _int(a, "request_id"))
    if not r:
        raise ToolError("Request nahi mili")
    try:
        new = RequestStatus(str(a.get("status", "")))
    except ValueError:
        raise ToolError("status galat hai")
    if new not in R.TRANSITIONS.get(r.status, set()):
        raise ToolError(f"{r.status.value} se {new.value} nahi ho sakta")
    return f"Request #{r.id} ({len(r.items)} items): {r.status.value} se {new.value} karna hai"


def _status_run(db, user, a):
    body = _body(StatusUpdate, status=a.get("status"), owner_note=str(a.get("owner_note", ""))[:500])
    return _call(R.update_status, _int(a, "request_id"), body, db=db, user=user).model_dump(mode="json")


def _cancel_summary(db, user, a):
    r = _call(R._get, db, _int(a, "request_id"), user)
    if r.status != RequestStatus.pending:
        raise ToolError("Sirf pending request cancel ho sakti hai")
    return f"Request #{r.id} cancel karni hai"


def _cancel_run(db, user, a):
    return _call(R.cancel_request, _int(a, "request_id"), db=db, user=user).model_dump(mode="json")


def _discount_in(db, a):
    scope, scope_id = "all", None
    if str(a.get("category") or "").strip():
        scope, scope_id = "category", _category(db, a.get("category")).id
    return _body(DiscountIn, kind=a.get("kind", "public"), name=str(a.get("name", "")).strip(), percent=a.get("percent"),
                 customer_id=a.get("customer_id"), scope=scope, scope_id=scope_id,
                 starts_on=a.get("starts_on") or None, ends_on=a.get("ends_on") or None)


def _discount_summary(db, user, a):
    d = _discount_in(db, a)
    where = "sab products" if d.scope == "all" else f"category {_category(db, a.get('category')).name}"
    when = f" ({d.starts_on or 'abhi se'} se {d.ends_on or 'jab tak band na karo'} tak)"
    if d.kind == "customer":
        c = db.get(User, d.customer_id)
        if not c or c.role != Role.customer:
            raise ToolError("Customer nahi mila. Pehle find_customer se uska id dhundo")
        return f"Khaas discount (sirf aapko dikhega): {c.name or c.phone} ko {d.percent:g}% ({where}){when}"
    return f"Sale discount '{d.name}': {d.percent:g}% ({where}){when}. Ye sabhi customers ko dikhega"


def _discount_run(db, user, a):
    return _call(DS.create_discount, _discount_in(db, a), db=db, user=user)


def _active_summary(db, user, a):
    d = db.get(Discount, _int(a, "discount_id"))
    if not d:
        raise ToolError("Discount nahi mila")
    return f"Discount '{d.name}' ko {'chalu' if a.get('active') else 'band'} karna hai"


def _active_run(db, user, a):
    body = _body(DiscountPatch, is_active=bool(a.get("active")))
    return _call(DS.edit_discount, _int(a, "discount_id"), body, db=db, user=user)


def _bill_summary(db, user, a):
    r = db.get(ShopRequest, _int(a, "request_id"))
    if not r:
        raise ToolError("Request nahi mili")
    if r.status not in B.BILLABLE:
        raise ToolError("Bill sirf accepted, ready ya delivered request ka banta hai")
    return f"Request #{r.id} ka bill banana hai"


def _bill_run(db, user, a):
    b = _call(B.create_bill, _int(a, "request_id"), BillIn(), db=db, user=user)
    return {"bill_no": b["bill_no"], "total": b["total"], "note": "Print karne ke liye app mein Requests -> Bill dabao"}


# ---------- registry ----------
SEARCH = Tool("search_products", "Dukaan ke products dhundo (naam, brand, size se). Customer ke sawal ke hisaab se chhote keywords do.",
              obj({"query": {"type": "string", "description": "jaise: cpvc elbow 3/4"}}, ["query"]), _search)
CHECK_STOCK = Tool("check_stock", "Ek product ka stock batao.", obj({"product_id": {"type": "integer"}}, ["product_id"]), _check_stock)
MY_REQUESTS = Tool("get_my_requests", "Is customer ki apni pichli requests aur unka status.", obj({}), _my_requests)
CREATE_REQUEST = Tool(
    "create_request", "Shop ko request bhejne ka proposal banao. User ko Confirm dabana hoga, tab hi request jaati hai.",
    obj({"items": {"type": "array", "items": obj({"product_id": {"type": "integer"}, "qty": {"type": "integer"}}, ["product_id", "qty"])},
         "note": {"type": "string"}}, ["items"]),
    _create_request_run, _create_request_summary)

LIST_REQUESTS = Tool("list_requests", "Requests ki list status ke hisaab se (default pending).",
                     obj({"status": {"type": "string", "enum": [s.value for s in RequestStatus]}}), _list_requests)
LOW_STOCK = Tool("low_stock_report", "Jin products ka stock kam hai unki list.", obj({}), _low_stock)
SALES = Tool("sales_summary", "Bikri ka hisaab (delivered requests): kul bikri, orders, average, sabse zyada bikne wale, requests ki halat.",
             obj({"period": {"type": "string", "enum": ["today", "7d", "30d", "90d"]}}), _sales)
ADD_PRODUCT = Tool(
    "add_product", "Naya product add karne ka proposal. Confirm ke baad hi add hota hai.",
    obj({"name": {"type": "string"}, "brand": {"type": "string"},
         "category": {"type": "string", "description": "Hardware, Electrical, Pipes ya Sanitary"},
         "size": {"type": "string"}, "unit": {"type": "string", "enum": ["piece", "meter", "kg", "box", "coil"]},
         "price": {"type": "number"}, "stock_qty": {"type": "integer"}, "low_stock_limit": {"type": "integer"}},
        ["name", "category", "price"]),
    _add_product_run, _add_product_summary)
UPDATE_PRICE = Tool("update_price", "Product ka price badalne ka proposal (Confirm ke baad).",
                    obj({"product_id": {"type": "integer"}, "price": {"type": "number"}}, ["product_id", "price"]),
                    _price_run, _price_summary)
UPDATE_STOCK = Tool("update_stock", "Product ka stock badalne ka proposal (Confirm ke baad).",
                    obj({"product_id": {"type": "integer"}, "stock_qty": {"type": "integer"}}, ["product_id", "stock_qty"]),
                    _stock_run, _stock_summary)
UPDATE_STATUS = Tool("update_request_status", "Request ka status badalne ka proposal: accepted, rejected, ready ya delivered (Confirm ke baad).",
                     obj({"request_id": {"type": "integer"}, "status": {"type": "string", "enum": ["accepted", "rejected", "ready", "delivered"]},
                          "owner_note": {"type": "string"}}, ["request_id", "status"]),
                     _status_run, _status_summary)

AI_USAGE = Tool("get_ai_usage", "AI ke calls, tokens aur errors ka hisaab.", obj({"days": {"type": "integer"}}), _ai_usage)
LIST_USERS = Tool("list_users", "Users ki list, role se filter kar sakte ho.",
                  obj({"role": {"type": "string", "enum": ["customer", "owner", "developer"]}}), _list_users)

LIST_CATEGORIES = Tool("list_categories", "Dukaan ki categories aur har mein kitne products hain.", obj({}), _list_categories)
BROWSE = Tool("browse_products", "Ek category ke products dikhao (jaise Pipes, Electrical, Hardware, Sanitary).",
              obj({"category": {"type": "string"}, "only_in_stock": {"type": "boolean"}, "limit": {"type": "integer"}}, ["category"]),
              _browse)
GET_OFFERS = Tool("get_offers", "Abhi chal rahe sale / festival offers.", obj({}), _offers)
SHOP_INFO = Tool("shop_info", "Dukaan ka naam, address, phone aur GST number.", obj({}), _shop_info)
GET_REQUEST = Tool("get_request", "Ek request ki poori jaankari (items, status, total).",
                   obj({"request_id": {"type": "integer"}}, ["request_id"]), _get_request)
CANCEL_REQUEST = Tool("cancel_request", "Apni pending request cancel karne ka proposal (Confirm ke baad).",
                      obj({"request_id": {"type": "integer"}}, ["request_id"]), _cancel_run, _cancel_summary)
CUSTOMER_REQUESTS = Tool("customer_requests", "Kisi ek customer ki pichli requests (customer_id se).",
                         obj({"customer_id": {"type": "integer"}}, ["customer_id"]), _customer_requests)
FIND_CUSTOMER = Tool("find_customer", "Customer ko naam ya phone se dhundo (id ke liye).",
                     obj({"query": {"type": "string"}}, ["query"]), _find_customer)
GET_DISCOUNTS = Tool("get_discounts", "Saare discounts: sale/festival aur khaas customer wale (sirf owner ke liye).", obj({}), _get_discounts)
INVENTORY = Tool("inventory_overview", "Products ka hisaab: kitne available, kam stock, khatam, category ke hisaab se, stock ki keemat.",
                 obj({}), _inventory)
STOCK_STATUS = Tool("stock_status", "Products ki availability list. status: all, ok, low (kam stock) ya out (khatam).",
                    obj({"status": {"type": "string", "enum": ["all", "ok", "low", "out"]}, "query": {"type": "string"}}), _stock_status)
CREATE_DISCOUNT = Tool(
    "create_discount",
    "Discount lagane ka proposal (Confirm ke baad). kind=public sabko dikhta hai (sale/festival); kind=customer sirf ek customer ke liye (customer_id chahiye).",
    obj({"kind": {"type": "string", "enum": ["public", "customer"]}, "name": {"type": "string"}, "percent": {"type": "number"},
         "customer_id": {"type": "integer"}, "category": {"type": "string", "description": "khali = sab products"},
         "starts_on": {"type": "string", "description": "YYYY-MM-DD"}, "ends_on": {"type": "string", "description": "YYYY-MM-DD"}},
        ["kind", "name", "percent"]),
    _discount_run, _discount_summary)
SET_DISCOUNT_ACTIVE = Tool("set_discount_active", "Discount chalu ya band karne ka proposal (Confirm ke baad).",
                           obj({"discount_id": {"type": "integer"}, "active": {"type": "boolean"}}, ["discount_id", "active"]),
                           _active_run, _active_summary)
CREATE_BILL = Tool("create_bill", "Request ka bill banane ka proposal (Confirm ke baad).",
                   obj({"request_id": {"type": "integer"}}, ["request_id"]), _bill_run, _bill_summary)
AI_ERRORS = Tool("get_ai_errors", "AI ki pichli errors.", obj({}), _ai_errors)

_BY_ROLE = {
    Role.customer: [SEARCH, BROWSE, LIST_CATEGORIES, GET_OFFERS, SHOP_INFO, CHECK_STOCK, MY_REQUESTS, GET_REQUEST,
                    CREATE_REQUEST, CANCEL_REQUEST],
    Role.owner: [SEARCH, BROWSE, LIST_CATEGORIES, GET_OFFERS, SHOP_INFO, CHECK_STOCK, LIST_REQUESTS, GET_REQUEST,
                 CUSTOMER_REQUESTS, FIND_CUSTOMER, LOW_STOCK, STOCK_STATUS, INVENTORY, SALES, GET_DISCOUNTS,
                 ADD_PRODUCT, UPDATE_PRICE, UPDATE_STOCK, UPDATE_STATUS, CREATE_DISCOUNT, SET_DISCOUNT_ACTIVE, CREATE_BILL],
    Role.developer: [AI_USAGE, AI_ERRORS, LIST_USERS],
}


def tools_for(role: Role) -> list[Tool]:
    return _BY_ROLE[role]