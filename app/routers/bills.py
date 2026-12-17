from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..billing import FORMATS, render_bill_html
from ..config import settings
from ..db import get_db
from ..gst import clean_gstin
from ..models import AuditLog, Bill, Request as ShopRequest, RequestItem, RequestStatus as S, Role, ShopProfile, User
from ..security import get_current_user, require_role

router = APIRouter(prefix="/bills", tags=["bills"])
STAFF = (Role.owner, Role.developer)
BILLABLE = (S.accepted, S.ready, S.delivered)
SNAP = ("name", "address", "phone", "gstin", "gst_percent", "bill_prefix", "footer")


class ShopIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    address: str = Field(default="", max_length=300)
    phone: str = Field(default="", max_length=20)
    gstin: str = ""
    gst_percent: float = Field(default=0, ge=0, le=28)
    bill_prefix: str = Field(default="HS", min_length=1, max_length=6, pattern=r"^[A-Za-z0-9]+$")
    footer: str = Field(default="", max_length=200)
    default_format: Literal["a4", "a5", "letter", "thermal80", "thermal58"] = "a4"

    @field_validator("gstin")
    @classmethod
    def _g(cls, v):
        return clean_gstin(v)


class BillIn(BaseModel):
    customer_name: str = Field(default="", max_length=120)
    customer_gstin: str = ""
    customer_address: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=200)

    @field_validator("customer_gstin")
    @classmethod
    def _g(cls, v):
        return clean_gstin(v)


class PrintIn(BaseModel):
    format: str | None = None


# ---------- helpers ----------
def _shop(db: Session) -> ShopProfile:
    s = db.get(ShopProfile, 1)
    if not s:
        s = ShopProfile(id=1)
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


def _shop_dict(s: ShopProfile) -> dict:
    return {k: getattr(s, k) for k in (*SNAP, "default_format")}


def _load_request(db: Session, rid: int) -> ShopRequest | None:
    stmt = (select(ShopRequest).where(ShopRequest.id == rid)
            .options(selectinload(ShopRequest.items).selectinload(RequestItem.product)))
    return db.scalar(stmt)


def _can_see(user: User, r: ShopRequest) -> bool:
    return user.role in STAFF or r.customer_id == user.id


def _bill_dict(b: Bill, r: ShopRequest) -> dict:
    shop = b.shop_snapshot or {}
    items = [{"name": i.product.name, "qty": i.qty, "rate": i.price_at_request,
              "amount": round(i.qty * i.price_at_request, 2), "mrp": i.mrp or i.price_at_request,
              "discount_percent": i.discount_percent or 0} for i in r.items]
    discount_total = round(sum(i.qty * ((i.mrp or i.price_at_request) - i.price_at_request) for i in r.items), 2)
    total = round(sum(i["amount"] for i in items), 2)
    tax = None
    pct = float(shop.get("gst_percent") or 0)
    if shop.get("gstin") and pct > 0:      # GST tabhi jab shop ka GST number aur % dono set hon (prices GST samet)
        taxable = round(total / (1 + pct / 100), 2)
        gst = round(total - taxable, 2)
        cgst = round(gst / 2, 2)
        tax = {"gst_percent": pct, "taxable": taxable, "cgst": cgst, "sgst": round(gst - cgst, 2)}
    return {"id": b.id, "bill_no": f"{shop.get('bill_prefix', 'HS')}-{b.id:05d}", "request_id": r.id,
            "request_status": r.status.value, "created_at": b.created_at, "customer_name": b.customer_name,
            "customer_phone": b.customer_phone, "customer_gstin": b.customer_gstin,
            "customer_address": b.customer_address, "note": b.note, "shop": shop, "items": items,
            "total": total, "tax": tax, "discount_total": discount_total}


def _audit(db: Session, user: User, action: str, eid: int, detail: dict):
    db.add(AuditLog(user_id=user.id, action=action, entity="bill", entity_id=eid, detail=detail))


# ---------- shop settings ----------
@router.get("/settings")
def get_settings(db: Session = Depends(get_db), _: User = Depends(require_role(*STAFF))):
    return {**_shop_dict(_shop(db)), "formats": [{"id": k, "label": v["label"]} for k, v in FORMATS.items()]}


@router.put("/settings")
def put_settings(body: ShopIn, db: Session = Depends(get_db), user: User = Depends(require_role(Role.owner))):
    if body.gst_percent > 0 and not body.gstin:
        raise HTTPException(400, "GST % lagane ke liye shop ka GST number bhi bharna hoga")
    s = _shop(db)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    _audit(db, user, "shop_settings", 1, {"gstin_set": bool(body.gstin), "gst_percent": body.gst_percent})
    db.commit()
    return _shop_dict(s)


# ---------- bills ----------
@router.get("/request/{rid}")
def bill_for_request(rid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = _load_request(db, rid)
    if not r or not _can_see(user, r):
        raise HTTPException(404, "Request nahi mili")
    b = db.scalar(select(Bill).where(Bill.request_id == rid))
    if not b:
        raise HTTPException(404, "Is request ka bill abhi nahi bana")
    return _bill_dict(b, r)


@router.post("/request/{rid}")
def create_bill(rid: int, body: BillIn, db: Session = Depends(get_db), user: User = Depends(require_role(Role.owner))):
    r = _load_request(db, rid)
    if not r:
        raise HTTPException(404, "Request nahi mili")
    if r.status not in BILLABLE:
        raise HTTPException(400, "Bill sirf accepted, ready ya delivered request ka banta hai")
    b = db.scalar(select(Bill).where(Bill.request_id == rid))
    if not b:
        customer = db.get(User, r.customer_id)
        b = Bill(request_id=rid, created_by=user.id, customer_phone=customer.phone,
                 customer_name=body.customer_name or r.bill_name or customer.name or "",
                 customer_gstin=body.customer_gstin or r.gstin or "",
                 customer_address=body.customer_address, note=body.note,
                 shop_snapshot={k: getattr(_shop(db), k) for k in SNAP})
        db.add(b)
        db.flush()
        _audit(db, user, "create", b.id, {"request_id": rid})
        db.commit()
        db.refresh(b)
    return _bill_dict(b, r)


@router.patch("/{bill_id}")
def edit_bill(bill_id: int, body: BillIn, db: Session = Depends(get_db), user: User = Depends(require_role(Role.owner))):
    """Sirf customer ki details badal sakte hain (bill number aur items nahi)."""
    b = db.get(Bill, bill_id)
    if not b:
        raise HTTPException(404, "Bill nahi mila")
    b.customer_name, b.customer_gstin = body.customer_name, body.customer_gstin
    b.customer_address, b.note = body.customer_address, body.note
    _audit(db, user, "edit", b.id, {})
    db.commit()
    return _bill_dict(b, _load_request(db, b.request_id))


@router.post("/{bill_id}/print-link")
def print_link(bill_id: int, body: PrintIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Chhota (10 minute ka) link jo browser mein bill kholta hai. Format owner chunta hai."""
    b = db.get(Bill, bill_id)
    r = _load_request(db, b.request_id) if b else None
    if not b or not r or not _can_see(user, r):
        raise HTTPException(404, "Bill nahi mila")
    fmt = body.format or _shop(db).default_format
    if fmt not in FORMATS:
        raise HTTPException(400, "Print format galat hai")
    token = jwt.encode({"bill": b.id, "purpose": "bill-print", "exp": datetime.now(timezone.utc) + timedelta(minutes=10)},
                       settings.jwt_secret, algorithm="HS256")
    return {"path": f"/bills/{b.id}/print?format={fmt}&t={token}", "format": fmt}


@router.get("/{bill_id}/print", response_class=HTMLResponse)
def print_bill(bill_id: int, t: str, format: str = "a4", auto: int = 1, db: Session = Depends(get_db)):
    try:
        data = jwt.decode(t, settings.jwt_secret, algorithms=["HS256"])
    except jwt.PyJWTError:
        return HTMLResponse("<h3>Link expire ho gaya. App se dobara Print dabao.</h3>", status_code=401)
    if data.get("purpose") != "bill-print" or data.get("bill") != bill_id:
        return HTMLResponse("<h3>Ye link is bill ka nahi hai.</h3>", status_code=401)
    if format not in FORMATS:
        raise HTTPException(400, "Print format galat hai")
    b = db.get(Bill, bill_id)
    r = _load_request(db, b.request_id) if b else None
    if not b or not r:
        raise HTTPException(404, "Bill nahi mila")
    return HTMLResponse(render_bill_html(_bill_dict(b, r), format, bool(auto)))