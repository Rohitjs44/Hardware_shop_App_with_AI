from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, Category, Discount, Product, Role, User
from ..pricing import active_discounts, best_discount, is_running, net_price
from ..schemas_requests import RequestItemIn
from ..security import get_current_user, require_role

router = APIRouter(prefix="/discounts", tags=["discounts"])
OWNER = require_role(Role.owner)      # banana, dekhna, badalna: sirf owner. Developer aur customer nahi.


class DiscountIn(BaseModel):
    kind: Literal["public", "customer"]
    name: str = Field(min_length=1, max_length=60)
    percent: float = Field(gt=0, le=90)
    customer_id: int | None = None
    scope: Literal["all", "category", "product"] = "all"
    scope_id: int | None = None
    starts_on: date | None = None
    ends_on: date | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.kind == "customer" and self.customer_id is None:
            raise ValueError("Khaas customer ke discount ke liye customer chunna zaroori hai")
        if self.kind == "public" and self.customer_id is not None:
            raise ValueError("Sale discount kisi ek customer ka nahi hota")
        if self.scope == "all":
            self.scope_id = None
        elif self.scope_id is None:
            raise ValueError("Category ya product chunna zaroori hai")
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("Khatam ki tareekh shuru se pehle nahi ho sakti")
        return self


class DiscountPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    percent: float | None = Field(default=None, gt=0, le=90)
    is_active: bool | None = None
    starts_on: date | None = None     # None bhejne par tareekh hat jaati hai
    ends_on: date | None = None


class QuoteIn(BaseModel):
    items: list[RequestItemIn] = Field(min_length=1, max_length=50)


# ---------- helpers ----------
def _scope_label(db: Session, d: Discount) -> str:
    if d.scope == "category":
        c = db.get(Category, d.scope_id)
        return f"Category: {c.name}" if c else "Category"
    if d.scope == "product":
        p = db.get(Product, d.scope_id)
        return f"Product: {p.name}" if p else "Product"
    return "Sab products"


def _out(db: Session, d: Discount) -> dict:
    cust = db.get(User, d.customer_id) if d.customer_id else None
    return {"id": d.id, "kind": d.kind, "name": d.name, "percent": d.percent, "scope": d.scope,
            "scope_id": d.scope_id, "scope_label": _scope_label(db, d),
            "customer": {"id": cust.id, "name": cust.name, "phone": cust.phone} if cust else None,
            "starts_on": d.starts_on, "ends_on": d.ends_on, "is_active": d.is_active, "running": is_running(d)}


def _audit(db: Session, user: User, action: str, d: Discount):
    # khaas customer ke discount ka % audit log mein nahi likhte
    detail = {"kind": d.kind} if d.kind == "customer" else {"kind": d.kind, "name": d.name, "percent": d.percent}
    db.add(AuditLog(user_id=user.id, action=action, entity="discount", entity_id=d.id, detail=detail))


# ---------- sabke liye ----------
@router.get("/public")
def public_offers(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    """Chalne wale sale / festival offers. Khaas customer wale discount yahan kabhi nahi aate."""
    return [{"name": d.name, "percent": d.percent, "scope": _scope_label(db, d), "ends_on": d.ends_on}
            for d in active_discounts(db) if d.kind == "public"]


@router.post("/quote")
def quote(body: QuoteIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Cart ka final price is user ke liye (sale + uska apna khaas discount, jo zyada ho)."""
    ids = [i.product_id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(400, "Ek product do baar mat daalo, qty badhao")
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids)))}
    discs = active_discounts(db)
    lines, total, mrp_total = [], 0.0, 0.0
    for it in body.items:
        p = products.get(it.product_id)
        if not p or not p.is_active:
            raise HTTPException(400, f"Product {it.product_id} available nahi hai")
        pct, label = best_discount(discs, p, user.id)
        price = net_price(p.price, pct)
        lines.append({"product_id": p.id, "name": p.name, "qty": it.qty, "mrp": p.price, "price": price,
                      "discount_percent": pct, "discount_label": label, "amount": round(price * it.qty, 2)})
        total += price * it.qty
        mrp_total += p.price * it.qty
    return {"lines": lines, "total": round(total, 2), "mrp_total": round(mrp_total, 2),
            "savings": round(mrp_total - total, 2)}


# ---------- sirf owner ----------
@router.get("")
def list_discounts(db: Session = Depends(get_db), _: User = Depends(OWNER)):
    return [_out(db, d) for d in db.scalars(select(Discount).order_by(Discount.id.desc()))]


@router.get("/customer-search")
def customer_search(query: str = "", db: Session = Depends(get_db), _: User = Depends(OWNER)):
    stmt = select(User).where(User.role == Role.customer, User.is_active.is_(True))
    if query:
        like = f"%{query}%"
        stmt = stmt.where(or_(User.phone.like(like), User.name.ilike(like)))
    return [{"id": u.id, "name": u.name, "phone": u.phone} for u in db.scalars(stmt.order_by(User.name, User.id).limit(20))]


@router.post("", status_code=201)
def create_discount(body: DiscountIn, db: Session = Depends(get_db), user: User = Depends(OWNER)):
    if body.kind == "customer":
        c = db.get(User, body.customer_id)
        if not c or c.role != Role.customer:
            raise HTTPException(400, "Ye customer nahi mila")
    if body.scope == "category" and not db.get(Category, body.scope_id):
        raise HTTPException(400, "Category nahi mili")
    if body.scope == "product" and not db.get(Product, body.scope_id):
        raise HTTPException(400, "Product nahi mila")
    d = Discount(**body.model_dump(), created_by=user.id)
    db.add(d)
    db.flush()
    _audit(db, user, "create", d)
    db.commit()
    db.refresh(d)
    return _out(db, d)


@router.patch("/{discount_id}")
def edit_discount(discount_id: int, body: DiscountPatch, db: Session = Depends(get_db), user: User = Depends(OWNER)):
    d = db.get(Discount, discount_id)
    if not d:
        raise HTTPException(404, "Discount nahi mila")
    for k in body.model_fields_set:
        v = getattr(body, k)
        if v is None and k in ("name", "percent", "is_active"):
            continue
        setattr(d, k, v)
    if d.starts_on and d.ends_on and d.ends_on < d.starts_on:
        raise HTTPException(400, "Khatam ki tareekh shuru se pehle nahi ho sakti")
    _audit(db, user, "edit", d)
    db.commit()
    db.refresh(d)
    return _out(db, d)


@router.delete("/{discount_id}", status_code=204)
def delete_discount(discount_id: int, db: Session = Depends(get_db), user: User = Depends(OWNER)):
    d = db.get(Discount, discount_id)
    if not d:
        raise HTTPException(404, "Discount nahi mila")
    _audit(db, user, "delete", d)
    db.delete(d)
    db.commit()