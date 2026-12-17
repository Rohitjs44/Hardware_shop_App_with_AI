from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..importer import ALIASES, TEMPLATE, BadFile, parse_csv
from ..models import AuditLog, Category, Product, Role, Unit, User
from ..security import require_role

router = APIRouter(prefix="/imports", tags=["import"])
STAFF = (Role.owner, Role.developer)
MAX_CHARS = 1_000_000


class ImportIn(BaseModel):
    csv: str = Field(min_length=1, max_length=MAX_CHARS)
    dry_run: bool = True              # True = sirf dekho, kuch save nahi hota
    update_existing: bool = True      # naam + brand + size same ho to purana product update karo


def _key(name: str, brand: str, size: str) -> tuple[str, str, str]:
    return (name.strip().lower(), (brand or "").strip().lower(), (size or "").strip().lower())


def _match_category(cats: list[Category], name: str) -> Category | None:
    n = name.strip().lower()
    for c in cats:
        if c.name.lower() == n:
            return c
    stem = n.rstrip("s")                  # "pipe" aur "Pipes" ek hi maane jaate hain
    return next((c for c in cats if c.name.lower().rstrip("s") == stem), None)


@router.get("/products/template")
def template(_: User = Depends(require_role(*STAFF))):
    return {"csv": TEMPLATE, "columns": {
        "zaroori": ["name", "category", "price"],
        "optional": ["brand", "size", "unit", "stock", "low_stock_limit", "description"],
        "header_ke_dusre_naam": {k: sorted(v) for k, v in ALIASES.items()}}}


@router.post("/products")
def import_products(body: ImportIn, db: Session = Depends(get_db), user: User = Depends(require_role(*STAFF))):
    try:
        rows, errors = parse_csv(body.csv)
    except BadFile as e:
        raise HTTPException(400, str(e))
    parse_errors = len(errors)                  # file ki galat lines (category wali baad mein jodi jaati hain)
    cats = db.scalars(select(Category)).all()
    existing = {_key(p.name, p.brand, p.size): p for p in db.scalars(select(Product))}
    created = updated = 0
    preview = []
    for r in rows:
        cat = _match_category(cats, r["category"])
        if not cat:
            errors.append({"row": r["line"], "message": f"Category '{r['category']}' nahi mili. Options: " + ", ".join(c.name for c in cats)})
            continue
        key = _key(r["name"], r["brand"], r["size"])
        p = existing.get(key)
        if p and not body.update_existing:
            errors.append({"row": r["line"], "message": f"'{r['name']}' pehle se hai (update band hai)"})
            continue
        if p:                                   # purana product: sirf wahi badlo jo file mein diya hai
            p.category_id, p.price, p.is_active = cat.id, r["price"], True
            if r["stock"] is not None:
                p.stock_qty = r["stock"]
            if r["low_stock_limit"] is not None:
                p.low_stock_limit = r["low_stock_limit"]
            if r["unit"]:
                p.unit = Unit(r["unit"])
            if r["description"]:
                p.description = r["description"]
            updated += 1
            action = "update"
        else:
            p = Product(name=r["name"], brand=r["brand"], category_id=cat.id, size=r["size"], price=r["price"],
                        unit=Unit(r["unit"] or "piece"), stock_qty=r["stock"] or 0,
                        low_stock_limit=5 if r["low_stock_limit"] is None else r["low_stock_limit"],
                        description=r["description"], created_by=user.id, is_active=True)
            db.add(p)
            existing[key] = p
            created += 1
            action = "naya"
        if len(preview) < 10:
            preview.append({"row": r["line"], "action": action, "name": r["name"], "brand": r["brand"],
                            "category": cat.name, "price": r["price"]})
    errors.sort(key=lambda e: e["row"])
    if body.dry_run:
        db.rollback()                           # sirf preview: kuch save nahi
    else:
        db.add(AuditLog(user_id=user.id, action="import", entity="product", entity_id=0,
                        detail={"created": created, "updated": updated, "skipped": len(errors)}))
        db.commit()
    return {"dry_run": body.dry_run, "total": len(rows) + parse_errors,
            "created": created, "updated": updated, "skipped": len(errors), "errors": errors[:100], "preview": preview}