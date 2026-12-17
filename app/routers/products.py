from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, Category, Product, Role, User
from ..pricing import active_discounts, best_discount, net_price
from ..schemas import PriceUpdate, ProductIn, ProductOut, ProductView, StockUpdate
from ..security import get_current_user, require_role

router = APIRouter(tags=["products"])
STAFF = (Role.owner, Role.developer)


def _views(db: Session, products) -> list[ProductView]:
    """Sirf public (sale/festival) discount dikhta hai. Kisi customer ka khaas discount yahan kabhi nahi aata."""
    public = [d for d in active_discounts(db) if d.kind == "public"]
    out = []
    for p in products:
        v = ProductView.model_validate(p)
        pct, label = best_discount(public, p, None)
        if pct > 0:
            v.sale_price, v.discount_percent, v.discount_label = net_price(p.price, pct), pct, label
        out.append(v)
    return out


@router.get("/categories")
def categories(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [{"id": c.id, "name": c.name} for c in db.scalars(select(Category))]


@router.get("/products", response_model=list[ProductView])
def list_products(
    query: str = "",
    category_id: int | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    stmt = select(Product)
    if user.role not in STAFF:          # customer ko sirf active products
        stmt = stmt.where(Product.is_active.is_(True))
    if query:
        like = f"%{query}%"
        stmt = stmt.where(or_(Product.name.ilike(like), Product.brand.ilike(like),
                              Product.description.ilike(like), Product.size.ilike(like)))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    stmt = stmt.order_by(Product.name).offset((page - 1) * limit).limit(limit)
    return _views(db, db.scalars(stmt).all())


@router.get("/products/low-stock", response_model=list[ProductOut])
def low_stock(db: Session = Depends(get_db), _: User = Depends(require_role(*STAFF))):
    stmt = select(Product).where(Product.is_active.is_(True), Product.stock_qty <= Product.low_stock_limit)
    return db.scalars(stmt).all()


def _get(db: Session, pid: int, user: User) -> Product:
    p = db.get(Product, pid)
    if not p or (not p.is_active and user.role not in STAFF):
        raise HTTPException(404, "Product nahi mila")
    return p


def _audit(db: Session, user: User, action: str, pid: int, detail: dict):
    db.add(AuditLog(user_id=user.id, action=action, entity="product", entity_id=pid, detail=detail))


@router.get("/products/{pid}", response_model=ProductView)
def get_product(pid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _views(db, [_get(db, pid, user)])[0]


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(body: ProductIn, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    if not db.get(Category, body.category_id):
        raise HTTPException(400, "Category galat hai")
    p = Product(**body.model_dump(), created_by=user.id)
    db.add(p)
    db.flush()
    _audit(db, user, "create", p.id, body.model_dump(mode="json"))
    db.commit()
    db.refresh(p)
    return p


@router.put("/products/{pid}", response_model=ProductOut)
def update_product(pid: int, body: ProductIn, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    p = _get(db, pid, user)
    before = {"price": p.price, "stock_qty": p.stock_qty}
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    _audit(db, user, "update", p.id, {"before": before, "after": body.model_dump(mode="json")})
    db.commit()
    db.refresh(p)
    return p


@router.patch("/products/{pid}/stock", response_model=ProductOut)
def update_stock(pid: int, body: StockUpdate, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    p = _get(db, pid, user)
    _audit(db, user, "stock", p.id, {"before": p.stock_qty, "after": body.stock_qty})
    p.stock_qty = body.stock_qty
    db.commit()
    db.refresh(p)
    return p


@router.patch("/products/{pid}/price", response_model=ProductOut)
def update_price(pid: int, body: PriceUpdate, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    p = _get(db, pid, user)
    _audit(db, user, "price", p.id, {"before": p.price, "after": body.price})
    p.price = body.price
    db.commit()
    db.refresh(p)
    return p


@router.delete("/products/{pid}", status_code=204)
def delete_product(pid: int, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    p = _get(db, pid, user)
    p.is_active = False                 # soft delete: purani requests ka data safe rehta hai
    _audit(db, user, "delete", p.id, {})
    db.commit()