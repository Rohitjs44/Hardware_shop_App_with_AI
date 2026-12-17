"""Discount ka hisaab. Sabse zyada wala ek hi discount lagta hai (dono jodte nahi)."""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Discount, Product

PRIVATE_LABEL = "Special discount"   # khaas customer ke discount ka naam customer ko yahi dikhta hai


def today_local() -> date:
    return datetime.now(timezone(timedelta(minutes=settings.utc_offset_minutes))).date()


def is_running(d: Discount, today: date | None = None) -> bool:
    today = today or today_local()
    return bool(d.is_active and (d.starts_on is None or d.starts_on <= today) and (d.ends_on is None or d.ends_on >= today))


def active_discounts(db: Session) -> list[Discount]:
    today = today_local()
    return [d for d in db.scalars(select(Discount).where(Discount.is_active.is_(True))) if is_running(d, today)]


def applies(d: Discount, product: Product, customer_id: int | None) -> bool:
    if d.kind == "customer" and d.customer_id != customer_id:
        return False
    if d.scope == "category":
        return product.category_id == d.scope_id
    if d.scope == "product":
        return product.id == d.scope_id
    return True


def best_discount(discounts: list[Discount], product: Product, customer_id: int | None = None) -> tuple[float, str]:
    """(percent, label). Koi discount na ho to (0, '')."""
    best: tuple[float, str] = (0.0, "")
    for d in discounts:
        if applies(d, product, customer_id) and d.percent > best[0]:
            best = (d.percent, d.name if d.kind == "public" else PRIVATE_LABEL)
    return best


def net_price(mrp: float, percent: float) -> float:
    return round(mrp * (1 - percent / 100), 2)