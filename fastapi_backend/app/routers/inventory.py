from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database import get_db
from app.models import Product, Order, OrderDetail, InventoryTransaction, Recommendation, Category, User
from app.permissions import require_permission
from app.schemas import InventoryAdjustRequest
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])

@router.get("/kpis")
def get_inventory_kpis(
    current_user: User = Depends(require_permission("inventory.view")),
    db: Session = Depends(get_db)
):
    products = db.query(Product.id, Product.stock_quantity, Product.reorder_level).all()
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    velocities = dict(
        db.query(
            OrderDetail.product_id,
            func.sum(OrderDetail.quantity).label("total_sold")
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(Order.status == "Completed", Order.order_date >= thirty_days_ago)\
         .group_by(OrderDetail.product_id).all()
    )

    total = len(products)
    low_stock = 0
    out_of_stock = 0
    dead_stock = 0

    for p in products:
        sold = float(velocities.get(p.id, 0))
        velocity = sold / 30.0
        days_rem = p.stock_quantity / velocity if velocity > 0 else 999

        if p.stock_quantity == 0:
            out_of_stock += 1
        elif p.stock_quantity > 0 and velocity == 0:
            dead_stock += 1
        elif days_rem > 90:
            dead_stock += 1
        elif p.stock_quantity < p.reorder_level:
            low_stock += 1

    return [
        {
            "label": "Total Products",
            "value": str(total),
            "trend": "up",
            "trendValue": "100%",
            "status": "neutral"
        },
        {
            "label": "Low Stock Items",
            "value": str(low_stock),
            "trend": "down",
            "trendValue": "Needs attention",
            "status": "warning"
        },
        {
            "label": "Out of Stock",
            "value": str(out_of_stock),
            "trend": "down",
            "trendValue": "Critical",
            "status": "critical"
        },
        {
            "label": "Dead Stock Risk",
            "value": str(dead_stock),
            "trend": "up",
            "trendValue": "> 90 days",
            "status": "warning"
        }
    ]

@router.get("")
def list_inventory(
    current_user: User = Depends(require_permission("inventory.view")),
    db: Session = Depends(get_db)
):
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    products = db.query(
        Product.id.label("productId"),
        Product.name.label("productName"),
        Product.sku,
        Category.name.label("category"),
        Product.stock_quantity.label("currentStock"),
        Product.reorder_level.label("reorderLevel")
    ).outerjoin(Category, Product.category_id == Category.id).all()

    velocities = dict(
        db.query(
            OrderDetail.product_id,
            func.sum(OrderDetail.quantity).label("total_sold")
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(Order.status == "Completed", Order.order_date >= thirty_days_ago)\
         .group_by(OrderDetail.product_id).all()
    )

    recs = dict(
        db.query(
            Recommendation.target_id,
            Recommendation.recommended_action
        ).filter(
            Recommendation.target_type == "product",
            Recommendation.type == "Inventory",
            Recommendation.status == "Pending"
        ).all()
    )

    results = []
    for p in products:
        sold = float(velocities.get(p.productId, 0))
        velocity = round(sold / 30.0, 2)
        days_rem = int(p.currentStock / velocity) if velocity > 0 else 999

        risk = "low"
        if p.currentStock == 0:
            risk = "critical"
        elif p.currentStock > 0 and velocity == 0:
            risk = "medium"
        elif days_rem > 90:
            risk = "medium"
        elif p.currentStock < p.reorderLevel or days_rem <= 7:
            risk = "high"

        rec_text = recs.get(p.productId)
        if not rec_text:
            if risk == "critical":
                rec_text = "Reorder immediately"
            elif risk == "high":
                rec_text = "Reorder soon"
            elif risk == "medium":
                rec_text = "Consider promotion or bundle"
            else:
                rec_text = "No action needed"

        results.append({
            "productId": str(p.productId),
            "productName": p.productName,
            "sku": p.sku,
            "category": p.category or "Uncategorized",
            "currentStock": p.currentStock,
            "reorderLevel": p.reorderLevel,
            "salesVelocity": velocity,
            "daysRemaining": days_rem,
            "riskLevel": risk,
            "recommendation": rec_text
        })

    return results

@router.post("/{product_id}/adjust")
def adjust_inventory(
    product_id: int,
    payload: InventoryAdjustRequest,
    current_user: User = Depends(require_permission("inventory.adjust")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    product = db.query(Product).filter(Product.workspace_id == ws_id, Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    qty = payload.quantity
    adj_type = payload.type.upper()

    old_stock = product.stock_quantity
    if adj_type == "IN":
        product.stock_quantity += qty
    elif adj_type == "OUT":
        if product.stock_quantity < qty:
            raise HTTPException(status_code=422, detail="Insufficient stock for adjustment")
        product.stock_quantity -= qty
    elif adj_type == "ADJUSTMENT":
        product.stock_quantity = qty
    else:
        raise HTTPException(status_code=422, detail="Invalid adjustment type")

    it = InventoryTransaction(
        workspace_id=ws_id,
        product_id=product.id,
        user_id=current_user.id,
        type=adj_type,
        quantity=qty,
        reference_type="adjustment",
        note=payload.note or f"Stock adjustment from {old_stock} to {product.stock_quantity}",
        created_at=datetime.utcnow()
    )
    db.add(it)
    db.commit()

    return {
        "message": "Stock adjusted successfully",
        "product_id": product.id,
        "new_stock": product.stock_quantity
    }
