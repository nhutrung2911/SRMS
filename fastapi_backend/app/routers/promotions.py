from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database import get_db
from app.models import Promotion, PromotionProduct, Product, Order, OrderDetail, User
from app.permissions import require_permission
from app.schemas import PromotionCreateRequest, PromotionUpdateRequest
from app.services.activity_logger import ActivityLogger

router = APIRouter(prefix="/api/promotions", tags=["Promotions"])

@router.get("/kpis")
def get_promotions_kpis(
    current_user: User = Depends(require_permission("promotions.view")),
    db: Session = Depends(get_db)
):
    now = datetime.utcnow()
    active_count = db.query(Promotion).filter(
        Promotion.status == "Active",
        Promotion.start_date <= now,
        Promotion.end_date >= now
    ).count()

    metrics = db.query(
        func.coalesce(func.sum(OrderDetail.total), 0).label("rev"),
        func.coalesce(func.sum(OrderDetail.discount_amount), 0).label("disc"),
        func.coalesce(func.sum(OrderDetail.profit), 0).label("prof")
    ).join(Order, OrderDetail.order_id == Order.id)\
     .filter(Order.status == "Completed", OrderDetail.promotion_id.isnot(None)).first()

    total_revenue = float(metrics[0])
    total_discount = float(metrics[1])
    total_profit = float(metrics[2])

    rev_discount_ratio = round(total_revenue / total_discount, 2) if total_discount > 0 else 0
    margin = round((total_profit / total_revenue) * 100, 1) if total_revenue > 0 else 0
    net_roi = round(((total_profit - total_discount) / total_discount) * 100, 1) if total_discount > 0 else 0

    return {
        "active_promotions": active_count,
        "revenue_from_promotions": total_revenue,
        "discount_cost": total_discount,
        "rev_discount_ratio": rev_discount_ratio,
        "profit_impact": total_profit,
        "margin": margin,
        "net_roi": net_roi
    }

@router.get("")
def list_promotions(
    search: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("promotions.view")),
    db: Session = Depends(get_db)
):
    now = datetime.utcnow()
    query = db.query(Promotion)
    if search:
        query = query.filter(Promotion.name.ilike(f"%{search}%"))

    promos = query.order_by(desc(Promotion.id)).all()

    results = []
    for promo in promos:
        prod_count = len(promo.products)

        details = db.query(
            func.count(func.distinct(Order.id)).label("ord_count"),
            func.coalesce(func.sum(OrderDetail.total), 0).label("rev"),
            func.coalesce(func.sum(OrderDetail.profit), 0).label("prof"),
            func.coalesce(func.sum(OrderDetail.discount_amount), 0).label("disc")
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(OrderDetail.promotion_id == promo.id, Order.status == "Completed").first()

        orders_count = int(details[0])
        total_rev = float(details[1])
        total_prof = float(details[2])
        total_disc = float(details[3])

        if promo.status == "Draft":
            display_status = "draft"
        elif promo.status == "Expired" or now > promo.end_date:
            display_status = "ended"
        elif now < promo.start_date:
            display_status = "scheduled"
        else:
            display_status = "active"

        margin = round((total_prof / total_rev) * 100, 2) if total_rev > 0 else 0
        roi_status = "Failed"
        if total_prof >= 0:
            roi_status = "Success" if margin >= 10 else "Weak"

        results.append({
            "id": promo.id,
            "name": promo.name,
            "discount_type": promo.discount_type,
            "discount_value": float(promo.discount_value),
            "start_date": promo.start_date.isoformat(),
            "end_date": promo.end_date.isoformat(),
            "min_order_value": float(promo.min_order_value or 0),
            "status": promo.status,
            "display_status": display_status,
            "total_products": prod_count,
            "orders_count": orders_count,
            "total_revenue": total_rev,
            "total_profit": total_prof,
            "total_discount": total_disc,
            "roi_status": roi_status,
            "margin": margin
        })

    return results

@router.get("/{promo_id}")
def get_promotion(
    promo_id: int,
    current_user: User = Depends(require_permission("promotions.view")),
    db: Session = Depends(get_db)
):
    promo = db.query(Promotion).filter(Promotion.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promotion not found")

    products = [{"id": p.id, "name": p.name, "sku": p.sku, "current_price": float(p.current_price)} for p in promo.products]

    return {
        "id": promo.id,
        "name": promo.name,
        "discount_type": promo.discount_type,
        "discount_value": float(promo.discount_value),
        "start_date": promo.start_date.isoformat(),
        "end_date": promo.end_date.isoformat(),
        "min_order_value": float(promo.min_order_value or 0),
        "status": promo.status,
        "products": products
    }

@router.post("", status_code=201)
def create_promotion(
    payload: PromotionCreateRequest,
    current_user: User = Depends(require_permission("promotions.manage")),
    db: Session = Depends(get_db)
):
    start_dt = datetime.fromisoformat(payload.start_date.replace("Z", "+00:00"))
    end_dt = datetime.fromisoformat(payload.end_date.replace("Z", "+00:00"))

    promo = Promotion(
        name=payload.name,
        discount_type=payload.discount_type,
        discount_value=payload.discount_value,
        start_date=start_dt,
        end_date=end_dt,
        min_order_value=payload.min_order_value or 0,
        status="Active",
        created_by=current_user.id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow()
    )
    db.add(promo)
    db.flush()

    if payload.product_ids:
        for pid in payload.product_ids:
            pp = PromotionProduct(promotion_id=promo.id, product_id=pid)
            db.add(pp)

    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="promotion.created",
        subject_type="promotion",
        subject_id=promo.id,
        description=f"Created promotion '{promo.name}'",
        metadata={"discount_value": float(promo.discount_value), "discount_type": promo.discount_type}
    )

    return {"message": "Promotion created successfully", "id": promo.id}

@router.put("/{promo_id}")
def update_promotion(
    promo_id: int,
    payload: PromotionUpdateRequest,
    current_user: User = Depends(require_permission("promotions.manage")),
    db: Session = Depends(get_db)
):
    promo = db.query(Promotion).filter(Promotion.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promotion not found")

    if payload.name is not None:
        promo.name = payload.name
    if payload.discount_type is not None:
        promo.discount_type = payload.discount_type
    if payload.discount_value is not None:
        promo.discount_value = payload.discount_value
    if payload.start_date is not None:
        promo.start_date = datetime.fromisoformat(payload.start_date.replace("Z", "+00:00"))
    if payload.end_date is not None:
        promo.end_date = datetime.fromisoformat(payload.end_date.replace("Z", "+00:00"))
    if payload.min_order_value is not None:
        promo.min_order_value = payload.min_order_value
    if payload.status is not None:
        promo.status = payload.status

    promo.updated_by = current_user.id
    promo.updated_at = datetime.utcnow()
    db.commit()

    return {"message": "Promotion updated successfully"}

@router.delete("/{promo_id}")
def delete_promotion(
    promo_id: int,
    current_user: User = Depends(require_permission("promotions.manage")),
    db: Session = Depends(get_db)
):
    promo = db.query(Promotion).filter(Promotion.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promotion not found")
    db.delete(promo)
    db.commit()
    return {"message": "Promotion deleted successfully"}
