from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database import get_db
from app.models import Promotion, PromotionProduct, Product, Category, Brand, Order, OrderDetail, User
from app.permissions import require_permission
from app.schemas import PromotionCreateRequest, PromotionUpdateRequest
from app.services.activity_logger import ActivityLogger
from app.tenant import require_workspace_id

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
    status_filter: Optional[str] = Query(None, alias="status"),
    current_user: User = Depends(require_permission("promotions.view")),
    db: Session = Depends(get_db)
):
    now = datetime.utcnow()
    query = db.query(Promotion)
    if search and search.strip():
        query = query.filter(Promotion.name.ilike(f"%{search.strip()}%"))

    promos = query.order_by(desc(Promotion.id)).all()
    if not promos:
        return []

    # Bulk aggregate product counts & order metrics (Zero N+1 queries!)
    prod_counts = dict(
        db.query(PromotionProduct.promotion_id, func.count(PromotionProduct.product_id))
        .group_by(PromotionProduct.promotion_id).all()
    )

    order_stats_rows = db.query(
        OrderDetail.promotion_id,
        func.count(func.distinct(Order.id)),
        func.coalesce(func.sum(OrderDetail.total), 0),
        func.coalesce(func.sum(OrderDetail.profit), 0),
        func.coalesce(func.sum(OrderDetail.discount_amount), 0),
    ).join(Order, OrderDetail.order_id == Order.id)\
     .filter(Order.status == "Completed", OrderDetail.promotion_id.isnot(None))\
     .group_by(OrderDetail.promotion_id).all()

    stats_map = {
        r[0]: (int(r[1]), float(r[2]), float(r[3]), float(r[4]))
        for r in order_stats_rows
    }

    results = []
    for promo in promos:
        prod_count = int(prod_counts.get(promo.id, 0))
        orders_count, total_rev, total_prof, total_disc = stats_map.get(promo.id, (0, 0.0, 0.0, 0.0))

        if promo.status == "Draft":
            display_status = "draft"
        elif promo.status == "Expired" or now > promo.end_date:
            display_status = "ended"
        elif now < promo.start_date:
            display_status = "scheduled"
        else:
            display_status = "active"

        if status_filter and status_filter.lower() != "all" and display_status != status_filter.lower():
            continue

        margin = round((total_prof / total_rev) * 100, 2) if total_rev > 0 else 0
        rev_discount_ratio = round(total_rev / total_disc, 2) if total_disc > 0 else 0

        if total_rev == 0 and total_prof == 0:
            roi_status = "No Data"
        elif total_prof >= 0:
            roi_status = "Success" if margin >= 10 else "Weak"
        else:
            roi_status = "Failed"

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
            "rev_discount_ratio": rev_discount_ratio,
            "roi_status": roi_status,
            "margin": margin,
        })

    return results

@router.get("/{promo_id}")
def get_promotion(
    promo_id: int,
    current_user: User = Depends(require_permission("promotions.view")),
    db: Session = Depends(get_db)
):
    now = datetime.utcnow()
    promo = db.query(Promotion).filter(Promotion.id == promo_id).first()
    if not promo:
        raise HTTPException(status_code=404, detail="Promotion not found")

    promo_products_rows = db.query(
        Product.id, Product.name, Product.sku,
        Product.current_price, Product.stock_quantity, Product.reorder_level,
        Category.name.label("category"), Brand.name.label("brand")
    ).join(PromotionProduct, PromotionProduct.product_id == Product.id)\
     .outerjoin(Category, Product.category_id == Category.id)\
     .outerjoin(Brand, Product.brand_id == Brand.id)\
     .filter(PromotionProduct.promotion_id == promo.id).all()

    products = [
        {
            "id": p.id,
            "name": p.name,
            "sku": p.sku,
            "price": float(p.current_price or 0),
            "current_price": float(p.current_price or 0),
            "stock": p.stock_quantity,
            "reorderLevel": p.reorder_level,
            "category": p.category or "Uncategorized",
            "brand": p.brand or "Generic",
        }
        for p in promo_products_rows
    ]
    product_ids = [p["id"] for p in products]

    stats = db.query(
        func.count(func.distinct(Order.id)),
        func.coalesce(func.sum(OrderDetail.total), 0),
        func.coalesce(func.sum(OrderDetail.profit), 0),
        func.coalesce(func.sum(OrderDetail.discount_amount), 0),
    ).join(Order, OrderDetail.order_id == Order.id)\
     .filter(Order.status == "Completed", OrderDetail.promotion_id == promo.id).first()

    orders_count = int(stats[0] or 0)
    revenue = float(stats[1] or 0)
    profit = float(stats[2] or 0)
    discount = float(stats[3] or 0)

    margin = round((profit / revenue) * 100, 2) if revenue > 0 else 0
    rev_discount_ratio = round(revenue / discount, 2) if discount > 0 else 0
    cost_per_order = round(discount / orders_count) if orders_count > 0 else 0

    if revenue == 0 and profit == 0:
        roi_status = "No Data"
    elif profit >= 0:
        roi_status = "Success" if margin >= 10 else "Weak"
    else:
        roi_status = "Failed"

    if promo.status == "Draft":
        display_status = "draft"
    elif promo.status == "Expired" or now > promo.end_date:
        display_status = "ended"
    elif now < promo.start_date:
        display_status = "scheduled"
    else:
        display_status = "active"

    # Before / During / After comparison
    duration_days = max(1, (promo.end_date - promo.start_date).days)
    before_start = promo.start_date - timedelta(days=duration_days)
    before_end = promo.start_date - timedelta(seconds=1)
    after_start = promo.end_date + timedelta(seconds=1)
    after_end = promo.end_date + timedelta(days=duration_days)

    is_collecting = now < promo.end_date or (now - promo.end_date).days < 1
    after_status = "collecting" if is_collecting else "available"
    before_revenue = 0.0
    during_revenue = 0.0
    after_revenue = None

    if product_ids:
        before_revenue = float(
            db.query(func.coalesce(func.sum(OrderDetail.total), 0))
            .join(Order, OrderDetail.order_id == Order.id)
            .filter(
                Order.status == "Completed",
                OrderDetail.product_id.in_(product_ids),
                Order.order_date >= before_start,
                Order.order_date <= before_end,
            ).scalar() or 0
        )

        during_end = min(now, promo.end_date)
        during_revenue = float(
            db.query(func.coalesce(func.sum(OrderDetail.total), 0))
            .join(Order, OrderDetail.order_id == Order.id)
            .filter(
                Order.status == "Completed",
                OrderDetail.product_id.in_(product_ids),
                Order.order_date >= promo.start_date,
                Order.order_date <= during_end,
            ).scalar() or 0
        )

        if not is_collecting:
            after_revenue = float(
                db.query(func.coalesce(func.sum(OrderDetail.total), 0))
                .join(Order, OrderDetail.order_id == Order.id)
                .filter(
                    Order.status == "Completed",
                    OrderDetail.product_id.in_(product_ids),
                    Order.order_date >= after_start,
                    Order.order_date <= min(after_end, now),
                ).scalar() or 0
            )

    uplift = round(((during_revenue - before_revenue) / before_revenue) * 100, 1) if before_revenue > 0 else (100.0 if during_revenue > 0 else 0.0)

    return {
        "id": promo.id,
        "name": promo.name,
        "discount_type": promo.discount_type,
        "discount_value": float(promo.discount_value),
        "start_date": promo.start_date.isoformat(),
        "end_date": promo.end_date.isoformat(),
        "min_order_value": float(promo.min_order_value or 0),
        "status": promo.status,
        "display_status": display_status,
        "products": products,
        "orders_count": orders_count,
        "revenue": revenue,
        "profit": profit,
        "discount_cost": discount,
        "rev_discount_ratio": rev_discount_ratio,
        "margin": margin,
        "cost_per_order": cost_per_order,
        "roi_status": roi_status,
        "comparison": {
            "before_revenue": before_revenue,
            "during_revenue": during_revenue,
            "after_revenue": after_revenue,
            "after_status": after_status,
            "uplift": uplift,
        }
    }

@router.post("", status_code=201)
def create_promotion(
    payload: PromotionCreateRequest,
    current_user: User = Depends(require_permission("promotions.manage")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    start_dt = datetime.fromisoformat(payload.start_date.replace("Z", "+00:00")).replace(tzinfo=None)
    end_dt = datetime.fromisoformat(payload.end_date.replace("Z", "+00:00")).replace(tzinfo=None)

    if payload.product_ids:
        unique_pids = set(payload.product_ids)
        owned_cnt = db.query(Product).filter(Product.workspace_id == ws_id, Product.id.in_(unique_pids)).count()
        if owned_cnt != len(unique_pids):
            raise HTTPException(status_code=404, detail="One or more products not found.")

    promo = Promotion(
        workspace_id=ws_id,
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
        for pid in set(payload.product_ids):
            db.add(PromotionProduct(promotion_id=promo.id, product_id=pid))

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
        promo.start_date = datetime.fromisoformat(payload.start_date.replace("Z", "+00:00")).replace(tzinfo=None)
    if payload.end_date is not None:
        promo.end_date = datetime.fromisoformat(payload.end_date.replace("Z", "+00:00")).replace(tzinfo=None)
    if payload.min_order_value is not None:
        promo.min_order_value = payload.min_order_value
    if payload.status is not None:
        promo.status = payload.status

    promo.updated_by = current_user.id
    promo.updated_at = datetime.utcnow()
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="promotion.updated",
        subject_type="promotion",
        subject_id=promo.id,
        description=f"Updated promotion '{promo.name}'",
        metadata={"status": promo.status, "discount_value": float(promo.discount_value)},
    )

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
    promo_name = promo.name
    db.query(PromotionProduct).filter(PromotionProduct.promotion_id == promo.id).delete(synchronize_session=False)
    db.delete(promo)
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="promotion.deleted",
        subject_type="promotion",
        subject_id=promo_id,
        description=f"Deleted promotion '{promo_name}'",
        metadata={},
    )
    return {"message": "Promotion deleted successfully"}
