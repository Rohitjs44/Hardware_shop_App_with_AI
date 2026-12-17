from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, Product, Request as ShopRequest, RequestItem, RequestStatus as S, Role, User
from ..pricing import active_discounts, best_discount, net_price
from ..schemas_requests import RequestIn, RequestItemOut, RequestOut, StatusUpdate
from ..security import get_current_user, require_role

router = APIRouter(prefix="/requests", tags=["requests"])
STAFF = (Role.owner, Role.developer)
TRANSITIONS = {S.pending: {S.accepted, S.rejected}, S.accepted: {S.ready}, S.ready: {S.delivered}}


def to_out(r: ShopRequest) -> RequestOut:
    items = [RequestItemOut(product_id=i.product_id, product_name=i.product.name, qty=i.qty,
                            price_at_request=i.price_at_request, mrp=i.mrp or i.price_at_request,
                            discount_percent=i.discount_percent or 0, discount_label=i.discount_label or "") for i in r.items]
    total = round(sum(i.qty * i.price_at_request for i in r.items), 2)
    return RequestOut(id=r.id, customer_id=r.customer_id, status=r.status, note=r.note,
                      owner_note=r.owner_note, created_at=r.created_at, items=items, total=total,
                      gstin=r.gstin or "", bill_name=r.bill_name or "")


def _audit(db: Session, user: User, action: str, rid: int, detail: dict):
    db.add(AuditLog(user_id=user.id, action=action, entity="request", entity_id=rid, detail=detail))


@router.post("", response_model=RequestOut, status_code=201)
def create_request(body: RequestIn, db: Session = Depends(get_db), user: User = Depends(require_role(Role.customer))):
    ids = [i.product_id for i in body.items]
    if len(set(ids)) != len(ids):
        raise HTTPException(400, "Ek product do baar mat daalo, qty badhao")
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids)))}
    for pid in ids:
        p = products.get(pid)
        if not p or not p.is_active:
            raise HTTPException(400, f"Product {pid} available nahi hai")
    r = ShopRequest(customer_id=user.id, note=body.note, gstin=body.gstin, bill_name=body.bill_name.strip())
    discs = active_discounts(db)
    r.items = []
    for i in body.items:
        p = products[i.product_id]
        pct, label = best_discount(discs, p, user.id)       # sale ya customer ka apna discount, jo zyada ho
        r.items.append(RequestItem(product_id=p.id, qty=i.qty, price_at_request=net_price(p.price, pct), mrp=p.price,
                                   discount_percent=pct, discount_label=label))
    db.add(r)
    db.flush()
    _audit(db, user, "create", r.id, {"items": len(r.items)})
    db.commit()
    db.refresh(r)
    return to_out(r)


@router.get("/mine", response_model=list[RequestOut])
def my_requests(db: Session = Depends(get_db), user: User = Depends(require_role(Role.customer))):
    stmt = select(ShopRequest).where(ShopRequest.customer_id == user.id).order_by(ShopRequest.id.desc())
    return [to_out(r) for r in db.scalars(stmt)]


@router.get("", response_model=list[RequestOut])
def all_requests(status: S | None = None, db: Session = Depends(get_db), _: User = Depends(require_role(*STAFF))):
    stmt = select(ShopRequest).order_by(ShopRequest.id.desc())
    if status:
        stmt = stmt.where(ShopRequest.status == status)
    return [to_out(r) for r in db.scalars(stmt)]


@router.get("/pending-count")
def pending_count(db: Session = Depends(get_db), _: User = Depends(require_role(*STAFF))):
    """Owner ke badge ke liye: kitni requests abhi pending hain."""
    n = db.scalar(select(func.count()).select_from(ShopRequest).where(ShopRequest.status == S.pending))
    return {"pending": n or 0}


def _get(db: Session, rid: int, user: User) -> ShopRequest:
    r = db.get(ShopRequest, rid)
    if not r or (user.role == Role.customer and r.customer_id != user.id):
        raise HTTPException(404, "Request nahi mili")    # dusre ki request ka pata bhi nahi chalta
    return r


@router.get("/{rid}", response_model=RequestOut)
def get_request(rid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return to_out(_get(db, rid, user))


@router.patch("/{rid}/status", response_model=RequestOut)
def update_status(rid: int, body: StatusUpdate, db: Session = Depends(get_db),
                  user: User = Depends(require_role(Role.owner))):
    r = _get(db, rid, user)
    if body.status not in TRANSITIONS.get(r.status, set()):
        raise HTTPException(400, f"{r.status.value} se {body.status.value} nahi ho sakta")
    if body.status == S.accepted:
        for i in r.items:
            if i.product.stock_qty < i.qty:
                raise HTTPException(400, f"{i.product.name}: stock kam hai ({i.product.stock_qty} bacha)")
        for i in r.items:
            i.product.stock_qty -= i.qty
    _audit(db, user, "status", r.id, {"before": r.status.value, "after": body.status.value})
    r.status = body.status
    if body.owner_note:
        r.owner_note = body.owner_note
    db.commit()
    db.refresh(r)
    return to_out(r)


@router.patch("/{rid}/cancel", response_model=RequestOut)
def cancel_request(rid: int, db: Session = Depends(get_db), user: User = Depends(require_role(Role.customer))):
    r = _get(db, rid, user)
    if r.status != S.pending:
        raise HTTPException(400, "Sirf pending request cancel ho sakti hai")
    _audit(db, user, "cancel", r.id, {})
    r.status = S.cancelled
    db.commit()
    db.refresh(r)
    return to_out(r)