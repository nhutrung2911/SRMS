from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from app.database import get_db
from app.models import Customer, CustomerSegment, Order, OrderDetail, User
from app.permissions import require_permission
from app.schemas import CustomerCreateRequest, CustomerUpdateRequest
from app.services.activity_logger import ActivityLogger
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api/customers", tags=["Customers"])

@router.get("/{customer_id}")
def get_customer_detail(
    customer_id: int,
    current_user: User = Depends(require_permission("customer.view")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    c = db.query(Customer).filter(Customer.id == customer_id, Customer.workspace_id == ws_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found.")

    seg = c.segment
    total_orders = int(c.total_orders or 0)
    total_spending = float(c.total_spending or 0)
    aov = round(total_spending / total_orders) if total_orders > 0 else 0

    recency_days = None
    if c.last_purchase_date:
        recency_days = max(0, (datetime.utcnow() - c.last_purchase_date).days)

    # 15 recent orders
    recent_orders = db.query(Order).filter(Order.customer_id == customer_id)\
        .order_by(desc(Order.order_date)).limit(15).all()

    formatted_orders = []
    for ord_item in recent_orders:
        item_count = sum(it.quantity for it in ord_item.items)
        formatted_orders.append({
            "id": ord_item.id,
            "order_date": ord_item.order_date.isoformat() if ord_item.order_date else None,
            "status": ord_item.status,
            "total_amount": float(ord_item.total_amount or 0),
            "discount_amount": float(ord_item.discount_amount or 0),
            "final_amount": float(ord_item.final_amount or 0),
            "items_count": item_count
        })

    # Spending trend by month (dialect-portable across MySQL & SQLite)
    completed_orders = db.query(Order.order_date, Order.final_amount).filter(
        Order.workspace_id == ws_id, Order.customer_id == customer_id, Order.status == "Completed"
    ).all()
    month_map: dict[str, list] = {}
    for odt, famt in completed_orders:
        if not odt:
            continue
        ym = odt.strftime("%Y-%m")
        if ym not in month_map:
            month_map[ym] = [0.0, 0]
        month_map[ym][0] += float(famt or 0)
        month_map[ym][1] += 1

    trend_data = []
    for ym in sorted(month_map.keys()):
        dt = datetime.strptime(ym, "%Y-%m")
        rev = month_map[ym][0]
        trend_data.append({
            "label": dt.strftime("%b %y"),
            "revenue": rev,
            "profit": round(rev * 0.25),
            "orders": int(month_map[ym][1])
        })

    segment_name = seg.segment_name if seg else "Recent"
    is_vip = seg.is_vip if seg else False
    if is_vip:
        cust_status = "vip"
    elif segment_name in ["At Risk", "Lost"]:
        cust_status = "at-risk"
    else:
        cust_status = "active"

    return {
        "customer": {
            "id": str(c.id),
            "name": c.name,
            "email": c.email if c.email else "N/A",
            "phone": c.phone if c.phone else "N/A",
            "address": c.address if c.address else "N/A",
            "created_at": c.created_at.isoformat() if c.created_at else None,
            "last_purchase": c.last_purchase_date.isoformat() if c.last_purchase_date else None,
            "recency_days": recency_days,
            "total_orders": total_orders,
            "total_spent": total_spending,
            "aov": aov,
            "clv": total_spending,
            "segment": segment_name.lower().replace(" ", "-"),
            "segment_name": segment_name,
            "status": cust_status,
            "rfm": {
                "r_score": seg.r_score if seg else 3,
                "f_score": seg.f_score if seg else 1,
                "m_score": seg.m_score if seg else 1,
                "is_vip": bool(is_vip),
                "calculated_at": seg.calculated_at.isoformat() if (seg and seg.calculated_at) else None
            }
        },
        "orders": formatted_orders,
        "trend": trend_data
    }

@router.post("", status_code=201)
def create_customer(
    payload: CustomerCreateRequest,
    current_user: User = Depends(require_permission("customer.create")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    email = payload.email.strip() if payload.email and payload.email.strip() else None
    if email:
        existing = db.query(Customer).filter(Customer.workspace_id == ws_id, Customer.email == email).first()
        if existing:
            raise HTTPException(status_code=422, detail="Email already registered")

    phone = payload.phone.strip() if payload.phone and payload.phone.strip() else None
    address = payload.address.strip() if payload.address and payload.address.strip() else None

    c = Customer(
        workspace_id=ws_id,
        name=payload.name.strip(),
        email=email,
        phone=phone,
        address=address,
        total_spending=0,
        total_orders=0,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(c)
    db.commit()
    db.refresh(c)

    # Initialize default segment
    seg = CustomerSegment(
        workspace_id=ws_id,
        customer_id=c.id,
        r_score=5,
        f_score=1,
        m_score=1,
        segment_name="Recent",
        is_vip=False,
        calculated_at=datetime.utcnow()
    )
    db.add(seg)
    db.commit()

    return {
        "message": "Customer created successfully",
        "id": c.id,
        "customer_id": c.id,
        "customer": {
            "id": c.id,
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "address": c.address
        }
    }

@router.put("/{customer_id}")
def update_customer(
    customer_id: int,
    payload: CustomerUpdateRequest,
    current_user: User = Depends(require_permission("customer.update")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    c = db.query(Customer).filter(Customer.id == customer_id, Customer.workspace_id == ws_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")

    old_data = {"name": c.name, "email": c.email, "phone": c.phone, "address": c.address}

    if payload.name is not None:
        c.name = payload.name.strip()
    if payload.email is not None:
        email_val = payload.email.strip() if payload.email.strip() else None
        if email_val and email_val != c.email:
            existing = db.query(Customer).filter(Customer.email == email_val, Customer.id != customer_id).first()
            if existing:
                raise HTTPException(status_code=422, detail="Email already exists.")
        c.email = email_val
    if payload.phone is not None:
        c.phone = payload.phone.strip() if payload.phone.strip() else None
    if payload.address is not None:
        c.address = payload.address.strip() if payload.address.strip() else None

    c.updated_at = datetime.utcnow()
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="customer.updated",
        subject_type="customer",
        subject_id=c.id,
        description=f"Updated contact information for customer #{c.id} ({c.name})",
        metadata={"old": old_data, "new": {"name": c.name, "email": c.email, "phone": c.phone, "address": c.address}}
    )

    return {
        "message": "Customer updated successfully",
        "customer": {
            "id": c.id,
            "name": c.name,
            "email": c.email,
            "phone": c.phone,
            "address": c.address
        }
    }
