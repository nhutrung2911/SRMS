from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, or_, func, String, cast
from app.database import get_db
from app.models import (
    Notification, Product, Recommendation, Customer, CustomerSegment, Order, Promotion, User
)
from app.auth import get_current_user
from app.permissions import PermissionService
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api", tags=["Notifications & Search"])

def _sync_live_notifications(db: Session, ws_id: int):
    """Ensures key operational anomalies for ws_id are reflected without duplicates."""
    now = datetime.utcnow()
    existing_titles = {
        n.title for n in db.query(Notification.title)
        .filter(Notification.workspace_id == ws_id)
        .order_by(desc(Notification.id)).limit(50).all()
    }

    # 1. Out of stock / Low stock check
    low_prods = db.query(Product).filter(
        Product.workspace_id == ws_id,
        Product.status == "Active",
        Product.stock_quantity <= Product.reorder_level
    ).order_by(Product.stock_quantity.asc()).limit(2).all()

    for lp in low_prods:
        title = f"Low stock alert: {lp.name} ({lp.stock_quantity} units)"
        if title not in existing_titles:
            db.add(Notification(
                workspace_id=ws_id,
                type="inventory",
                severity="warning" if lp.stock_quantity > 0 else "danger",
                title=title,
                message=f"SKU {lp.sku} reached reorder threshold ({lp.reorder_level} units).",
                target_page="inventory",
                target_id=str(lp.id),
                created_at=now,
            ))
            existing_titles.add(title)

    # 2. Pending Recommendations
    pending_recs = db.query(func.count(Recommendation.id)).filter(
        Recommendation.workspace_id == ws_id, Recommendation.status == "Pending"
    ).scalar() or 0
    if pending_recs > 0:
        rec_title = f"{pending_recs} operational recommendations awaiting review"
        if rec_title not in existing_titles:
            db.add(Notification(
                workspace_id=ws_id,
                type="recommendation",
                severity="info",
                title=rec_title,
                message="Review pricing, restock, and VIP retention actions.",
                target_page="ai-recommendations",
                created_at=now,
            ))
            existing_titles.add(rec_title)

    # 3. At-Risk VIP customers
    at_risk_vips = db.query(func.count(CustomerSegment.id)).filter(
        CustomerSegment.workspace_id == ws_id,
        CustomerSegment.segment_name == "At Risk",
        CustomerSegment.is_vip == True,
    ).scalar() or 0
    if at_risk_vips > 0:
        vip_title = f"Churn risk: {at_risk_vips} VIP customer(s) in At-Risk cohort"
        if vip_title not in existing_titles:
            db.add(Notification(
                workspace_id=ws_id,
                type="customer",
                severity="danger",
                title=vip_title,
                message="High-LTV customers show declining purchase recency.",
                target_page="customers-analytics",
                created_at=now,
            ))

    db.commit()

@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    _sync_live_notifications(db, ws_id)

    allowed_types = []
    if PermissionService.can(current_user, "inventory.view"):
        allowed_types.append("inventory")
    if PermissionService.can(current_user, "recommendations.view"):
        allowed_types.append("recommendation")
    if PermissionService.can(current_user, "customer_analytics.view"):
        allowed_types.append("customer")
    if PermissionService.can(current_user, "orders.view"):
        allowed_types.append("order")

    if not allowed_types:
        return {"unread_count": 0, "items": []}

    rows = db.query(Notification).filter(
        Notification.workspace_id == ws_id,
        Notification.type.in_(allowed_types)
    ).order_by(desc(Notification.created_at), desc(Notification.id)).limit(15).all()

    unread_cnt = sum(1 for r in rows if not r.is_read)

    return {
        "unread_count": unread_cnt,
        "items": [
            {
                "id": r.id,
                "type": r.type,
                "severity": r.severity,
                "title": r.title,
                "message": r.message,
                "target_page": r.target_page,
                "target_id": r.target_id,
                "is_read": bool(r.is_read),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }

@router.post("/notifications/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    db.query(Notification).filter(
        Notification.workspace_id == ws_id, Notification.is_read == False
    ).update({"is_read": True})
    db.commit()
    return {"message": "All notifications marked as read"}

@router.put("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    n = db.query(Notification).filter(Notification.workspace_id == ws_id, Notification.id == notif_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"message": "Marked as read"}

@router.get("/search")
def global_search(
    q: str = Query("", min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    term = q.strip()
    if not term:
        return {"results": []}

    like_term = f"%{term}%"
    results = []

    # 1. Search Products
    if PermissionService.can(current_user, "products.view"):
        prods = db.query(Product).filter(
            or_(Product.name.ilike(like_term), Product.sku.ilike(like_term))
        ).limit(5).all()
        can_detail = PermissionService.can(current_user, "product_analytics.view")
        for p in prods:
            results.append({
                "category": "Product",
                "id": str(p.id),
                "title": p.name,
                "subtitle": f"{p.sku} · Stock: {p.stock_quantity} · ₫{int(float(p.current_price)):,}",
                "page": "product-detail" if can_detail else "products",
                "paramKey": "productId" if can_detail else None,
            })

    # 2. Search Orders
    if PermissionService.can(current_user, "orders.view"):
        ord_query = db.query(Order, Customer.name).join(Customer, Order.customer_id == Customer.id)
        if term.isdigit():
            ord_query = ord_query.filter(or_(Order.id == int(term), Customer.name.ilike(like_term)))
        else:
            ord_query = ord_query.filter(
                or_(cast(Order.id, String).ilike(like_term), Customer.name.ilike(like_term))
            )
        for o, c_name in ord_query.order_by(desc(Order.id)).limit(5).all():
            results.append({
                "category": "Order",
                "id": str(o.id),
                "title": f"Order #{o.id} — {c_name}",
                "subtitle": f"{o.status} · ₫{int(float(o.final_amount)):,}",
                "page": "orders",
                "paramKey": "orderId",
            })

    # 3. Search Customers (Strict RBAC: Staff blocked from Customer Analytics/Detail)
    if PermissionService.can(current_user, "customer.view"):
        custs = db.query(Customer).filter(
            or_(
                Customer.name.ilike(like_term),
                Customer.email.ilike(like_term),
                Customer.phone.ilike(like_term),
            )
        ).limit(5).all()
        for c in custs:
            results.append({
                "category": "Customer",
                "id": str(c.id),
                "title": c.name,
                "subtitle": f"{c.phone or c.email or 'No contact'} · {c.total_orders or 0} orders",
                "page": "customer-detail",
                "paramKey": "customerId",
            })

    # 4. Search Promotions
    if PermissionService.can(current_user, "promotions.view"):
        promos = db.query(Promotion).filter(Promotion.name.ilike(like_term)).limit(4).all()
        for pr in promos:
            results.append({
                "category": "Promotion",
                "id": str(pr.id),
                "title": pr.name,
                "subtitle": f"{pr.status} · -{int(float(pr.discount_value))}{'%' if pr.discount_type == 'PERCENT' else '₫'}",
                "page": "promotion-detail",
                "paramKey": "promotionId",
            })

    return {"results": results}
