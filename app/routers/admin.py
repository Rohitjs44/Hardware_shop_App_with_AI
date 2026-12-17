from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, Role, User
from ..schemas import RoleChange, UserOut
from ..security import require_role

router = APIRouter(prefix="/admin", tags=["developer"])
dev_only = require_role(Role.developer)


@router.get("/users", response_model=list[UserOut])
def users(db: Session = Depends(get_db), _: User = Depends(dev_only)):
    return db.scalars(select(User).order_by(User.id)).all()


@router.patch("/users/{uid}/role", response_model=UserOut)
def change_role(uid: int, body: RoleChange, db: Session = Depends(get_db), me: User = Depends(dev_only)):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User nahi mila")
    if u.role == Role.developer:
        raise HTTPException(403, "Developer ka role badla nahi ja sakta")
    if body.role not in (Role.customer, Role.owner):
        raise HTTPException(403, "Developer role kisi ko nahi diya ja sakta, sirf customer ya owner")
    db.add(AuditLog(user_id=me.id, action="role", entity="user", entity_id=uid,
                    detail={"before": u.role.value, "after": body.role.value}))
    u.role = body.role
    db.commit()
    db.refresh(u)
    return u


@router.get("/audit-logs")
def audit_logs(limit: int = 50, db: Session = Depends(get_db), _: User = Depends(dev_only)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))
    return [{"id": r.id, "user_id": r.user_id, "action": r.action, "entity": r.entity,
             "entity_id": r.entity_id, "detail": r.detail, "at": r.created_at} for r in rows]