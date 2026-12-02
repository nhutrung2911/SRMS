import re
import random
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User, Role, Workspace, Category, Product, Customer, CustomerSegment, Order, OrderDetail
from app.auth import verify_password, get_password_hash, create_access_token, get_current_user, oauth2_scheme, revoke_token
from app.schemas import LoginRequest, UpdateProfileRequest, UpdatePasswordRequest
from app.services.activity_logger import ActivityLogger

router = APIRouter(prefix="/api", tags=["Auth"])

class RegisterRequest(BaseModel):
    store_name: str
    name: str
    email: str
    password: str
    seed_sample_data: bool = True

class DemoLoginRequest(BaseModel):
    role: str = "admin"

def _slugify(text_val: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text_val.strip().lower()).strip("-")
    return s[:80] or "store"

def _user_payload(user: User, db: Session) -> dict:
    role_name = user.role.name.lower() if user.role else "staff"
    ws = db.query(Workspace).filter(Workspace.id == (user.workspace_id or 1)).first()
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role_id": user.role_id,
        "role": role_name,
        "status": user.status,
        "workspace_id": user.workspace_id or 1,
        "workspace_name": ws.name if ws else "SRMS Workspace",
    }

@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
    if not user or not verify_password(payload.password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )
    if user.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản đã bị khóa"
        )

    user.last_login_at = datetime.utcnow()
    db.commit()

    u_data = _user_payload(user, db)
    token = create_access_token(data={"sub": str(user.id), "email": user.email, "role": u_data["role"], "ws": u_data["workspace_id"]})
    return {"user": u_data, "token": token}

@router.post("/register", status_code=201)
def register_workspace(payload: RegisterRequest, db: Session = Depends(get_db)):
    email_clean = payload.email.strip().lower()
    if not payload.store_name.strip() or not payload.name.strip() or not email_clean:
        raise HTTPException(status_code=422, detail="Store name, full name, and email are required.")
    if len(payload.password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters.")
    if db.query(User).filter(User.email == email_clean).first():
        raise HTTPException(status_code=422, detail="Email is already registered.")

    now = datetime.utcnow()
    base_slug = _slugify(payload.store_name)
    slug = f"{base_slug}-{random.randint(1000, 9999)}"

    ws = Workspace(
        name=payload.store_name.strip(),
        slug=slug,
        plan="Starter Free",
        created_at=now,
        updated_at=now,
    )
    db.add(ws)
    db.flush()

    admin_role = db.query(Role).filter(Role.name == "admin").first()
    role_id = admin_role.id if admin_role else 1

    owner = User(
        workspace_id=ws.id,
        role_id=role_id,
        name=payload.name.strip(),
        email=email_clean,
        password=get_password_hash(payload.password),
        status="Active",
        last_login_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(owner)
    db.flush()
    ws.owner_id = owner.id

    # Optional starter sample dataset isolated to this new workspace
    if payload.seed_sample_data:
        cat = db.query(Category).first()
        if not cat:
            cat = Category(name="General", created_at=now, updated_at=now)
            db.add(cat)
            db.flush()

        starter_skus = [
            ("Áo Thun Cotton Basic", f"WS{ws.id}-001", 120000, 250000, 85),
            ("Tai Nghe Bluetooth Pro", f"WS{ws.id}-002", 340000, 620000, 42),
            ("Bình Giữ Nhiệt Inox 500ml", f"WS{ws.id}-003", 95000, 210000, 120),
        ]
        created_prods = []
        for p_name, p_sku, p_cost, p_price, p_stock in starter_skus:
            p = Product(
                workspace_id=ws.id,
                category_id=cat.id,
                name=p_name,
                sku=p_sku,
                cost_price=p_cost,
                base_price=p_price,
                current_price=p_price,
                stock_quantity=p_stock,
                reorder_level=20,
                status="Active",
                created_at=now,
                updated_at=now,
            )
            db.add(p)
            created_prods.append(p)
        db.flush()

        c = Customer(
            workspace_id=ws.id,
            name="Khách hàng mẫu #1",
            phone=f"090{ws.id:07d}"[:10],
            total_spending=500000,
            total_orders=1,
            last_purchase_date=now - timedelta(days=1),
            created_at=now - timedelta(days=5),
            updated_at=now,
        )
        db.add(c)
        db.flush()
        db.add(CustomerSegment(
            customer_id=c.id, r_score=5, f_score=3, m_score=4,
            segment_name="Loyal", is_vip=True, calculated_at=now
        ))

        sample_ord = Order(
            workspace_id=ws.id,
            customer_id=c.id,
            staff_id=owner.id,
            channel="Shopee",
            external_order_code=f"WS{ws.id}SP001",
            total_amount=500000,
            discount_amount=0,
            final_amount=500000,
            platform_fee=72500,
            shipping_fee_seller=15000,
            affiliate_fee=0,
            net_profit=500000 - 240000 - 87500,
            status="Completed",
            order_date=now - timedelta(days=1),
            created_at=now - timedelta(days=1),
            updated_at=now,
        )
        db.add(sample_ord)
        db.flush()
        db.add(OrderDetail(
            order_id=sample_ord.id,
            product_id=created_prods[0].id,
            quantity=2,
            unit_price=250000,
            cost_price=120000,
            discount_amount=0,
            total=500000,
            profit=260000,
        ))

    db.commit()
    db.refresh(owner)

    u_data = _user_payload(owner, db)
    token = create_access_token(data={"sub": str(owner.id), "email": owner.email, "role": u_data["role"], "ws": ws.id})
    return {"message": f"Workspace '{ws.name}' created successfully!", "user": u_data, "token": token}

@router.post("/demo-login")
def demo_sandbox_login(payload: DemoLoginRequest, db: Session = Depends(get_db)):
    role_email_map = {
        "admin": "admin@srms.com",
        "director": "director@srms.com",
        "manager": "manager@srms.com",
        "staff": "staff1@srms.com",
        "customer_service": "cs@srms.com",
    }
    target_email = role_email_map.get(payload.role.lower(), "admin@srms.com")
    user = db.query(User).filter(User.email == target_email).first()
    if not user:
        raise HTTPException(status_code=404, detail="Demo account not found.")

    user.last_login_at = datetime.utcnow()
    db.commit()

    u_data = _user_payload(user, db)
    token = create_access_token(data={"sub": str(user.id), "email": user.email, "role": u_data["role"], "ws": u_data["workspace_id"]})
    return {"user": u_data, "token": token}

@router.post("/logout")
def logout(
    token: Optional[str] = Depends(oauth2_scheme),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if token:
        revoke_token(token, db)
    return {"message": "Logged out successfully"}

@router.get("/user")
def get_user_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    u_data = _user_payload(current_user, db)
    u_data["created_at"] = current_user.created_at.isoformat() if current_user.created_at else None
    return u_data

@router.put("/user/profile")
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    old_name = current_user.name
    current_user.name = payload.name
    current_user.updated_at = datetime.utcnow()
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="update",
        subject_type="User",
        subject_id=current_user.id,
        description=f"User {current_user.id} updated profile information",
        metadata={"old_name": old_name, "new_name": payload.name}
    )

    return {
        "message": "Profile updated successfully",
        "user": _user_payload(current_user, db)
    }

@router.put("/user/password")
def update_password(
    payload: UpdatePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if payload.new_password != payload.new_password_confirmation:
        raise HTTPException(status_code=422, detail="Password confirmation does not match")
    if len(payload.new_password) < 6:
        raise HTTPException(status_code=422, detail="Password must be at least 6 characters")
    if not verify_password(payload.current_password, current_user.password):
        raise HTTPException(status_code=422, detail="The provided current password does not match our records.")

    current_user.password = get_password_hash(payload.new_password)
    current_user.updated_at = datetime.utcnow()
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="update_password",
        subject_type="User",
        subject_id=current_user.id,
        description=f"User {current_user.id} updated their password",
        metadata={}
    )

    return {"message": "Password updated successfully"}
