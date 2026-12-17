"""Owner/developer ke dashboards: products ki availability aur bikri (sales)."""
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..db import get_db
from ..models import Product, Request as ShopRequest, RequestItem, RequestStatus as S, Role, User
from ..security import require_role

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
STAFF_ONLY = require_role(Role.owner, Role.developer)
PERIODS = {"today": 1, "7d": 7, "30d": 30, "90d": 90}
ORDER = {"out": 0, "low": 1, "ok": 2}


def availability(p: Product) -> str:
    """out = stock khatam, low = limit ya usse kam, ok = theek."""
    if p.stock_qty <= 0:
        return "out"
    if p.stock_qty <= p.low_stock_limit:
        return "low"
    return "ok"


@router.get("/products")
def product_dashboard(db: Session = Depends(get_db), _: User = Depends(STAFF_ONLY)):
    products = db.scalars(select(Product).options(selectinload(Product.category))).all()
    active = [p for p in products if p.is_active]
    counts: Counter = Counter()
    cats: dict = defaultdict(lambda: {"total": 0, "low": 0, "out": 0})
    for p in active:
        a = availability(p)
        counts[a] += 1
        c = cats[p.category.name]
        c["total"] += 1
        if a != "ok":
            c[a] += 1
    return {
        "total": len(active), "ok": counts["ok"], "low": counts["low"], "out": counts["out"],
        "hidden": len(products) - len(active),
        "stock_value": round(sum(p.price * p.stock_qty for p in active), 2),
        "by_category": [{"category": k, **v} for k, v in sorted(cats.items())],
    }


@router.get("/availability")
def availability_list(status: str = "all", query: str = "", db: Session = Depends(get_db),
                      _: User = Depends(STAFF_ONLY)):
    if status not in ("all", "ok", "low", "out"):
        raise HTTPException(400, "status galat hai (all, ok, low ya out)")
    stmt = select(Product).options(selectinload(Product.category)).where(Product.is_active.is_(True))
    if query:
        like = f"%{query}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.brand.ilike(like), Product.size.ilike(like)))
    rows = []
    for p in db.scalars(stmt.order_by(Product.name)):
        a = availability(p)
        if status != "all" and a != status:
            continue
        rows.append({"id": p.id, "name": p.name, "brand": p.brand, "size": p.size, "unit": p.unit.value,
                     "price": p.price, "stock_qty": p.stock_qty, "low_stock_limit": p.low_stock_limit,
                     "availability": a, "category": p.category.name})
    rows.sort(key=lambda r: (ORDER[r["availability"]], r["name"]))
    return rows[:300]


def _local(t: datetime, tz) -> datetime:
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return t.astimezone(tz)


@router.get("/sales")
def sales_dashboard(period: str = "7d", db: Session = Depends(get_db), _: User = Depends(STAFF_ONLY)):
    """Bikri = delivered requests. Din local time (settings.utc_offset_minutes) ke hisaab se."""
    if period not in PERIODS:
        raise HTTPException(400, "period galat hai (today, 7d, 30d ya 90d)")
    tz = timezone(timedelta(minutes=settings.utc_offset_minutes))
    days = PERIODS[period]
    start_day = (datetime.now(tz) - timedelta(days=days - 1)).date()
    start_utc = datetime.combine(start_day, time.min, tzinfo=tz).astimezone(timezone.utc)

    stmt = (select(ShopRequest)
            .options(selectinload(ShopRequest.items).selectinload(RequestItem.product))
            .where(or_(ShopRequest.updated_at >= start_utc, ShopRequest.created_at >= start_utc,
                       ShopRequest.status.in_([S.accepted, S.ready]))))
    by_day = {start_day + timedelta(days=i): [0.0, 0] for i in range(days)}
    top: dict = defaultdict(lambda: [0, 0.0])
    counts: Counter = Counter()
    revenue = in_progress = 0.0
    orders = 0
    for r in db.scalars(stmt):
        total = sum(i.qty * i.price_at_request for i in r.items)
        if r.status in (S.accepted, S.ready):
            in_progress += total
        if _local(r.created_at, tz).date() >= start_day:
            counts[r.status.value] += 1
        if r.status == S.delivered:
            d = _local(r.updated_at, tz).date()
            if d in by_day:
                by_day[d][0] += total
                by_day[d][1] += 1
                revenue += total
                orders += 1
                for i in r.items:
                    t = top[i.product.name]
                    t[0] += i.qty
                    t[1] += i.qty * i.price_at_request
    best = sorted(top.items(), key=lambda kv: kv[1][1], reverse=True)[:5]
    return {
        "period": period, "days": days, "revenue": round(revenue, 2), "orders": orders,
        "avg_order": round(revenue / orders, 2) if orders else 0,
        "in_progress_value": round(in_progress, 2), "status_counts": dict(counts),
        "by_day": [{"date": d.isoformat(), "revenue": round(v[0], 2), "orders": v[1]} for d, v in sorted(by_day.items())],
        "top_products": [{"name": n, "qty": v[0], "revenue": round(v[1], 2)} for n, v in best],
    }