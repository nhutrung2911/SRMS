import re
import random
import secrets
from datetime import datetime, timedelta
from typing import Optional
import httpx
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.config import settings
from app.database import get_db
from app.models import User, Role, Workspace, Category, Product, Customer, CustomerSegment, Order, OrderDetail
from app.auth import verify_password, get_password_hash, create_access_token, get_current_user, oauth2_scheme, revoke_token
from app.schemas import LoginRequest, UpdateProfileRequest, UpdatePasswordRequest
from app.services.activity_logger import ActivityLogger
from app.tenant import tenant_context, unscoped_tenant_context

router = APIRouter(prefix="/api", tags=["Auth"])

class RegisterRequest(BaseModel):
    store_name: str
    name: str
    email: str
    password: str
    seed_sample_data: bool = True

class DemoLoginRequest(BaseModel):
    role: str = "admin"

class GoogleAuthRequest(BaseModel):
    credential: str
    store_name: Optional[str] = None
    seed_sample_data: bool = True

def _verify_google_id_token(credential: str) -> dict:
    """Verifies a Google Identity Services ID token against Google's tokeninfo endpoint."""
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is not configured on server (missing GOOGLE_CLIENT_ID).",
        )
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": credential},
            )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach Google authentication service.",
        )

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google credential.",
        )

    info = resp.json()
    if info.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token audience mismatch.",
        )
    if str(info.get("email_verified", "")).lower() != "true":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email is not verified.",
        )
    email = (info.get("email") or "").strip().lower()
    sub = (info.get("sub") or "").strip()
    if not email or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incomplete Google profile payload.",
        )
    return {
        "sub": sub,
        "email": email,
        "name": (info.get("name") or email.split("@")[0]).strip()[:150],
        "picture": (info.get("picture") or "").strip()[:500] or None,
    }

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
        "avatar_url": user.avatar_url,
        "google_linked": bool(user.google_id),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "role_id": user.role_id,
        "role": role_name,
        "status": user.status,
        "workspace_id": user.workspace_id or 1,
        "workspace_name": ws.name if ws else "SRMS Workspace",
    }

@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    with unscoped_tenant_context():
        user = db.query(User).filter(User.email == payload.email.strip().lower()).first()
        if not user or not verify_password(payload.password, user.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )
        if user.status != "Active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Account is suspended"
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
    with unscoped_tenant_context():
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

    with tenant_context(ws.id):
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
                ("Essential Cotton Tee", f"WS{ws.id}-001", 120000, 250000, 85),
                ("Wireless ANC Earbuds", f"WS{ws.id}-002", 340000, 620000, 42),
                ("Insulated Steel Tumbler 500ml", f"WS{ws.id}-003", 95000, 210000, 120),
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
                name="Sample Customer #1",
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
                workspace_id=ws.id,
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

@router.get("/auth/google/config")
def get_google_auth_config():
    return {
        "enabled": bool(settings.GOOGLE_CLIENT_ID),
        "client_id": settings.GOOGLE_CLIENT_ID or "",
    }

@router.post("/auth/google")
def google_sign_in_or_register(payload: GoogleAuthRequest, db: Session = Depends(get_db)):
    if not payload.credential or not payload.credential.strip():
        raise HTTPException(status_code=422, detail="Google credential token is required.")

    g_info = _verify_google_id_token(payload.credential.strip())
    now = datetime.utcnow()

    with unscoped_tenant_context():
        existing_user = db.query(User).filter(
            or_(User.google_id == g_info["sub"], User.email == g_info["email"])
        ).first()

        if existing_user:
            if existing_user.status != "Active":
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Tài khoản đã bị khóa")
            if not existing_user.google_id:
                existing_user.google_id = g_info["sub"]
            if g_info["picture"]:
                existing_user.avatar_url = g_info["picture"]
            existing_user.last_login_at = now
            existing_user.updated_at = now
            db.commit()

            u_data = _user_payload(existing_user, db)
            token = create_access_token(
                data={"sub": str(existing_user.id), "email": existing_user.email, "role": u_data["role"], "ws": u_data["workspace_id"]}
            )
            return {"user": u_data, "token": token, "is_new_user": False}

    # New Gmail user -> auto-create isolated SaaS Workspace + Admin owner account
    ws_name = (payload.store_name or f"{g_info['name']}'s Store").strip()[:150]
    slug = f"{_slugify(ws_name)}-{random.randint(1000, 9999)}"
    ws = Workspace(
        name=ws_name,
        slug=slug,
        plan="Starter Free",
        created_at=now,
        updated_at=now,
    )
    db.add(ws)
    db.flush()

    admin_role = db.query(Role).filter(Role.name == "admin").first()
    role_id = admin_role.id if admin_role else 1

    with tenant_context(ws.id):
        owner = User(
            workspace_id=ws.id,
            role_id=role_id,
            name=g_info["name"],
            email=g_info["email"],
            password=get_password_hash(secrets.token_urlsafe(32)),
            google_id=g_info["sub"],
            avatar_url=g_info["picture"],
            status="Active",
            last_login_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(owner)
        db.flush()
        ws.owner_id = owner.id

        if payload.seed_sample_data:
            cat = db.query(Category).first()
            if not cat:
                cat = Category(name="General", created_at=now, updated_at=now)
                db.add(cat)
                db.flush()

            p = Product(
                workspace_id=ws.id,
                category_id=cat.id,
                name="Starter Sample SKU",
                sku=f"WS{ws.id}-G001",
                cost_price=150000,
                base_price=320000,
                current_price=320000,
                stock_quantity=60,
                reorder_level=15,
                status="Active",
                created_at=now,
                updated_at=now,
            )
            db.add(p)
            db.flush()

            c = Customer(
                workspace_id=ws.id,
                name="Sample Marketplace Buyer",
                phone=f"091{ws.id:07d}"[:10],
                total_spending=320000,
                total_orders=1,
                last_purchase_date=now - timedelta(days=1),
                created_at=now - timedelta(days=3),
                updated_at=now,
            )
            db.add(c)
            db.flush()
            db.add(CustomerSegment(
                workspace_id=ws.id,
                customer_id=c.id, r_score=5, f_score=2, m_score=3,
                segment_name="Recent", is_vip=False, calculated_at=now
            ))

            sample_ord = Order(
                workspace_id=ws.id,
                customer_id=c.id,
                staff_id=owner.id,
                channel="Shopee",
                external_order_code=f"WS{ws.id}GSP01",
                total_amount=320000,
                discount_amount=0,
                final_amount=320000,
                platform_fee=46400,
                shipping_fee_seller=15000,
                affiliate_fee=0,
                net_profit=320000 - 150000 - 61400,
                status="Completed",
                order_date=now - timedelta(days=1),
                created_at=now - timedelta(days=1),
                updated_at=now,
            )
            db.add(sample_ord)
            db.flush()
            db.add(OrderDetail(
                order_id=sample_ord.id,
                product_id=p.id,
                quantity=1,
                unit_price=320000,
                cost_price=150000,
                discount_amount=0,
                total=320000,
                profit=170000,
            ))

        db.commit()
        db.refresh(owner)

        ActivityLogger.log(
            db=db,
            user_id=owner.id,
            action="user.registered_google",
            subject_type="user",
            subject_id=owner.id,
            description=f"Created workspace '{ws.name}' via Google Sign-In ({owner.email})",
            metadata={"workspace_id": ws.id, "email": owner.email},
            workspace_id=ws.id,
        )

        u_data = _user_payload(owner, db)
    token = create_access_token(
        data={"sub": str(owner.id), "email": owner.email, "role": u_data["role"], "ws": ws.id}
    )
    return {
        "message": f"Workspace '{ws.name}' created via Google successfully!",
        "user": u_data,
        "token": token,
        "is_new_user": True,
    }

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
    with unscoped_tenant_context():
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
    clean_name = (payload.name or "").strip()
    if not clean_name:
        raise HTTPException(status_code=422, detail="Display name cannot be empty.")

    old_name = current_user.name
    old_email = current_user.email
    current_user.name = clean_name[:150]

    if payload.email is not None:
        clean_email = payload.email.strip().lower()
        if not clean_email or "@" not in clean_email or "." not in clean_email.split("@")[-1]:
            raise HTTPException(status_code=422, detail="Please enter a valid email address.")
        if clean_email != current_user.email:
            with unscoped_tenant_context():
                clash = db.query(User).filter(User.email == clean_email, User.id != current_user.id).first()
            if clash:
                raise HTTPException(status_code=422, detail="This email address is already used by another account.")
            current_user.email = clean_email[:150]

    if payload.avatar_url is not None:
        av = payload.avatar_url.strip()
        if len(av) > 300_000:
            raise HTTPException(status_code=413, detail="Avatar image is too large (max ~220 KB).")
        if av and not (av.startswith("https://") or av.startswith("http://") or av.startswith("data:image/")):
            raise HTTPException(status_code=422, detail="Avatar must be an image URL or uploaded image.")
        current_user.avatar_url = av or None

    current_user.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(current_user)

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="update",
        subject_type="User",
        subject_id=current_user.id,
        description=f"User {current_user.id} updated profile information",
        metadata={"old_name": old_name, "new_name": current_user.name, "old_email": old_email, "new_email": current_user.email}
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
