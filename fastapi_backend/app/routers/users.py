from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import User, Role
from app.auth import get_password_hash
from app.permissions import require_permission
from app.services.activity_logger import ActivityLogger
from app.tenant import unscoped_tenant_context

router = APIRouter(prefix="/api/users", tags=["Users"])

class UserCreatePayload(BaseModel):
    name: str
    email: str
    password: Optional[str] = "password"
    role: str = "staff"

class UserUpdatePayload(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    status: Optional[str] = None

@router.get("")
def list_users(
    current_user: User = Depends(require_permission("system.manage")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    users = db.query(User).filter(User.workspace_id == ws_id).order_by(User.id.asc()).all()
    roles_map = {r.id: r.name.lower() for r in db.query(Role).all()}

    items = []
    for u in users:
        r_name = roles_map.get(u.role_id, "staff")
        items.append({
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "role_id": u.role_id,
            "role": r_name,
            "status": u.status,
            "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        })

    stats = {
        "total": len(items),
        "active": sum(1 for u in items if u["status"] == "Active"),
        "admins": sum(1 for u in items if u["role"] == "admin"),
        "inactive": sum(1 for u in items if u["status"] != "Active"),
    }

    return {"users": items, "stats": stats}

@router.post("", status_code=201)
def create_user(
    payload: UserCreatePayload,
    current_user: User = Depends(require_permission("system.manage")),
    db: Session = Depends(get_db)
):
    email_clean = payload.email.strip().lower()
    if not payload.name.strip() or not email_clean:
        raise HTTPException(status_code=422, detail="Name and email are required.")

    with unscoped_tenant_context():
        if db.query(User).filter(User.email == email_clean).first():
            raise HTTPException(status_code=422, detail="Email is already registered.")

    role_obj = db.query(Role).filter(Role.name == payload.role.lower()).first()
    if not role_obj:
        raise HTTPException(status_code=422, detail=f"Invalid role: {payload.role}")

    pwd = payload.password if payload.password and len(payload.password) >= 6 else "password"
    now = datetime.utcnow()

    new_user = User(
        workspace_id=current_user.workspace_id or 1,
        name=payload.name.strip(),
        email=email_clean,
        password=get_password_hash(pwd),
        role_id=role_obj.id,
        status="Active",
        created_at=now,
        updated_at=now,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="user.created",
        subject_type="user",
        subject_id=new_user.id,
        description=f"Created team account {new_user.email} with role '{role_obj.name}'",
        metadata={"email": new_user.email, "role": role_obj.name}
    )

    return {
        "message": "User created successfully",
        "user": {
            "id": new_user.id,
            "name": new_user.name,
            "email": new_user.email,
            "role_id": new_user.role_id,
            "role": role_obj.name.lower(),
            "status": new_user.status,
        }
    }

@router.put("/{user_id}")
def update_user(
    user_id: int,
    payload: UserUpdatePayload,
    current_user: User = Depends(require_permission("system.manage")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    target = db.query(User).filter(User.id == user_id, User.workspace_id == ws_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    changes = {}
    if payload.role is not None:
        role_obj = db.query(Role).filter(Role.name == payload.role.lower()).first()
        if not role_obj:
            raise HTTPException(status_code=422, detail=f"Invalid role: {payload.role}")
        if target.id == current_user.id and role_obj.name.lower() != "admin":
            raise HTTPException(status_code=422, detail="You cannot remove your own Admin privileges.")
        changes["old_role_id"] = target.role_id
        target.role_id = role_obj.id
        changes["new_role"] = role_obj.name.lower()

    if payload.status is not None:
        if payload.status not in ("Active", "Inactive"):
            raise HTTPException(status_code=422, detail="Status must be Active or Inactive.")
        if target.id == current_user.id and payload.status != "Active":
            raise HTTPException(status_code=422, detail="You cannot deactivate your own account.")
        changes["old_status"] = target.status
        target.status = payload.status
        changes["new_status"] = payload.status

    if payload.name is not None and payload.name.strip():
        target.name = payload.name.strip()

    target.updated_at = datetime.utcnow()
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="user.updated",
        subject_type="user",
        subject_id=target.id,
        description=f"Updated user account {target.email}",
        metadata=changes
    )

    role_name = target.role.name.lower() if target.role else "staff"
    return {
        "message": "User updated successfully",
        "user": {
            "id": target.id,
            "name": target.name,
            "email": target.email,
            "role_id": target.role_id,
            "role": role_name,
            "status": target.status,
        }
    }
