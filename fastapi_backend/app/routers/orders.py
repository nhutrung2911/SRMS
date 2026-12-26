from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc, or_, cast, String
from app.database import get_db
from app.models import (
    Order, OrderDetail, Product, Customer, Promotion, Payment,
    InventoryTransaction, RevenueDaily, Notification, User
)
from app.permissions import require_permission, PermissionService
from app.auth import get_current_user
from app.schemas import OrderCreateRequest, OrderUpdateRequest
from app.services.activity_logger import ActivityLogger
from app.services.rfm_service import RfmService
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api", tags=["Orders"])

ALLOWED_ORDER_TRANSITIONS: dict[str, set[str]] = {
    "Pending": {"Processing", "Completed", "Cancelled"},
    "Processing": {"Completed", "Cancelled"},
    "Completed": {"Refunded"},
    "Cancelled": set(),
    "Refunded": set(),
}


def _resolve_order_net_profit(order: Order) -> float:
    """
    Returns the order's realized net profit after marketplace fees.
    Falls back to sum(OrderDetail.profit) minus order-level fees only for legacy rows where net_profit is NULL.
    """
    if order.net_profit is not None:
        return float(order.net_profit)
    gross_profit = sum(float(it.profit or 0) for it in order.items)
    fees = (
        float(order.platform_fee or 0)
        + float(order.shipping_fee_seller or 0)
        + float(order.affiliate_fee or 0)
    )
    return gross_profit - fees

@router.get("/orders")
def list_orders(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=200),
    search: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    channel: Optional[str] = Query(None),
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    query = db.query(
        Order.id,
        Order.customer_id,
        Order.staff_id,
        Order.channel,
        Order.external_order_code,
        Order.total_amount,
        Order.discount_amount,
        Order.final_amount,
        Order.platform_fee,
        Order.shipping_fee_seller,
        Order.affiliate_fee,
        Order.net_profit,
        Order.status,
        Order.order_date,
        Order.created_at,
        Order.updated_at,
        Customer.name.label("customer_name")
    ).join(Customer, Order.customer_id == Customer.id).filter(Order.workspace_id == ws_id)

    if search and search.strip():
        term = search.strip()
        like_t = f"%{term}%"
        if term.isdigit():
            query = query.filter(or_(Order.id == int(term), Order.external_order_code.ilike(like_t), Customer.name.ilike(like_t)))
        else:
            query = query.filter(or_(cast(Order.id, String).ilike(like_t), Order.external_order_code.ilike(like_t), Customer.name.ilike(like_t)))

    if status_filter and status_filter.lower() != "all":
        query = query.filter(Order.status.ilike(status_filter.strip()))

    if channel and channel.lower() != "all":
        query = query.filter(Order.channel == channel.strip())

    total = query.count()
    rows = query.order_by(desc(Order.order_date), desc(Order.id))\
                .offset((page - 1) * per_page).limit(per_page).all()

    data = [
        {
            "id": o.id,
            "customer_id": o.customer_id,
            "staff_id": o.staff_id,
            "channel": o.channel or "POS",
            "external_order_code": o.external_order_code,
            "total_amount": float(o.total_amount or 0),
            "discount_amount": float(o.discount_amount or 0),
            "final_amount": float(o.final_amount or 0),
            "platform_fee": float(o.platform_fee or 0),
            "shipping_fee_seller": float(o.shipping_fee_seller or 0),
            "affiliate_fee": float(o.affiliate_fee or 0),
            "net_profit": float(o.net_profit) if o.net_profit is not None else None,
            "status": o.status,
            "order_date": o.order_date.isoformat() if o.order_date else None,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "updated_at": o.updated_at.isoformat() if o.updated_at else None,
            "customer_name": o.customer_name
        }
        for o in rows
    ]

    last_page = max(1, (total + per_page - 1) // per_page)
    return {
        "data": data,
        "current_page": page,
        "per_page": per_page,
        "total": total,
        "last_page": last_page,
    }

@router.get("/orders/{order_id}")
def get_order_detail(
    order_id: int,
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    order = db.query(Order).filter(Order.id == order_id, Order.workspace_id == ws_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    items = db.query(
        OrderDetail.id,
        OrderDetail.order_id,
        OrderDetail.product_id,
        OrderDetail.promotion_id,
        OrderDetail.quantity,
        OrderDetail.unit_price,
        OrderDetail.cost_price,
        OrderDetail.discount_amount,
        OrderDetail.total,
        OrderDetail.profit,
        Product.name.label("product_name"),
        Product.sku,
        Promotion.name.label("promotion_name")
    ).join(Product, OrderDetail.product_id == Product.id)\
     .outerjoin(Promotion, OrderDetail.promotion_id == Promotion.id)\
     .filter(OrderDetail.order_id == order_id).all()

    item_list = [
        {
            "id": it.id,
            "order_id": it.order_id,
            "product_id": it.product_id,
            "promotion_id": it.promotion_id,
            "quantity": it.quantity,
            "unit_price": float(it.unit_price or 0),
            "cost_price": float(it.cost_price or 0),
            "discount_amount": float(it.discount_amount or 0),
            "total": float(it.total or 0),
            "profit": float(it.profit or 0),
            "product_name": it.product_name,
            "sku": it.sku,
            "promotion_name": it.promotion_name
        }
        for it in items
    ]

    return {
        "id": order.id,
        "customer_id": order.customer_id,
        "staff_id": order.staff_id,
        "channel": order.channel or "POS",
        "external_order_code": order.external_order_code,
        "total_amount": float(order.total_amount or 0),
        "discount_amount": float(order.discount_amount or 0),
        "final_amount": float(order.final_amount or 0),
        "platform_fee": float(order.platform_fee or 0),
        "shipping_fee_seller": float(order.shipping_fee_seller or 0),
        "affiliate_fee": float(order.affiliate_fee or 0),
        "net_profit": float(order.net_profit) if order.net_profit is not None else None,
        "status": order.status,
        "order_date": order.order_date.isoformat() if order.order_date else None,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        "customer_name": order.customer.name if order.customer else None,
        "email": order.customer.email if order.customer else None,
        "phone": order.customer.phone if order.customer else None,
        "items": item_list
    }

@router.post("/orders", status_code=201)
def create_order(
    payload: OrderCreateRequest,
    current_user: User = Depends(require_permission("orders.create")),
    db: Session = Depends(get_db)
):
    if not payload.items:
        raise HTTPException(status_code=422, detail="Order items cannot be empty")

    ws_id = require_workspace_id(current_user)
    customer = db.query(Customer).filter(Customer.workspace_id == ws_id, Customer.id == payload.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    total_amount = 0.0
    total_discount = 0.0
    final_amount = 0.0
    items_to_create = []

    now = datetime.utcnow()

    for item in payload.items:
        product = db.query(Product).filter(Product.workspace_id == ws_id, Product.id == item.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product ID {item.product_id} not found.")

        unit_price = float(product.current_price)
        item_total_before_discount = unit_price * item.quantity
        item_discount = 0.0

        if item.promotion_id:
            promo = db.query(Promotion).filter(Promotion.workspace_id == ws_id, Promotion.id == item.promotion_id).first()
            if not promo:
                raise HTTPException(status_code=404, detail=f"Promotion ID {item.promotion_id} not found.")
            if promo.status == "Active" and promo.start_date <= now <= promo.end_date:
                if promo.discount_type == "PERCENT":
                    item_discount = item_total_before_discount * (float(promo.discount_value) / 100.0)
                else:
                    item_discount = float(promo.discount_value) * item.quantity

        item_total = max(0.0, item_total_before_discount - item_discount)
        item_profit = item_total - (float(product.cost_price) * item.quantity)

        total_amount += item_total_before_discount
        total_discount += item_discount
        final_amount += item_total

        items_to_create.append({
            "product_id": product.id,
            "promotion_id": item.promotion_id if item.promotion_id else None,
            "quantity": item.quantity,
            "unit_price": unit_price,
            "cost_price": float(product.cost_price),
            "discount_amount": item_discount,
            "total": item_total,
            "profit": item_profit
        })

    net_profit = sum(float(it["profit"]) for it in items_to_create)

    order = Order(
        workspace_id=ws_id,
        customer_id=customer.id,
        staff_id=current_user.id,
        total_amount=total_amount,
        discount_amount=total_discount,
        final_amount=final_amount,
        platform_fee=0,
        shipping_fee_seller=0,
        affiliate_fee=0,
        net_profit=net_profit,
        status="Pending",
        order_date=now,
        created_at=now,
        updated_at=now
    )
    db.add(order)
    db.flush()

    for item_data in items_to_create:
        db.add(OrderDetail(order_id=order.id, **item_data))

    db.add(Payment(
        order_id=order.id,
        payment_method=payload.payment_method,
        amount=final_amount,
        status="Unpaid",
        created_at=now
    ))
    db.commit()

    return {"message": "Order created successfully", "id": order.id}

@router.put("/orders/{order_id}")
def update_order_status(
    order_id: int,
    payload: OrderUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    ws_id = current_user.workspace_id or 1
    order = db.query(Order).filter(Order.id == order_id, Order.workspace_id == ws_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    new_status = payload.status
    old_status = order.status

    if new_status == old_status:
        return {"message": "Order is already in this status"}

    if new_status in ["Cancelled", "Refunded"]:
        if not PermissionService.can(current_user, "orders.cancel_refund"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden. Only Admin or Manager can cancel or refund orders."
            )
    else:
        if not PermissionService.can(current_user, "orders.update_progress"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden. You do not have permission to update order status."
            )

    allowed_targets = ALLOWED_ORDER_TRANSITIONS.get(old_status, set())
    if new_status not in allowed_targets:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid order status transition from '{old_status}' to '{new_status}'.",
        )

    now = datetime.utcnow()
    order_day = order.order_date.date() if order.order_date else date.today()
    needs_rfm_recompute = False

    try:
        if new_status == "Completed" and old_status in ("Pending", "Processing"):
            for item in order.items:
                product = db.query(Product).filter(Product.workspace_id == ws_id, Product.id == item.product_id).with_for_update().first()
                if not product or product.stock_quantity < item.quantity:
                    avail = product.stock_quantity if product else 0
                    pname = product.name if product else f"#{item.product_id}"
                    raise HTTPException(
                        status_code=422,
                        detail=f"Insufficient stock for product: {pname}. Requested: {item.quantity}, Available: {avail}"
                    )

                product.stock_quantity -= item.quantity
                if product.stock_quantity == 0:
                    product.status = "Out of Stock"

                if product.stock_quantity <= product.reorder_level:
                    db.add(Notification(
                        workspace_id=ws_id,
                        type="inventory",
                        severity="danger" if product.stock_quantity == 0 else "warning",
                        title=f"Low stock alert: {product.name} ({product.stock_quantity} left)",
                        message=f"Order #{order.id} completion pushed stock to reorder threshold ({product.reorder_level} units).",
                        target_page="inventory",
                        target_id=str(product.id),
                        created_at=now,
                    ))

                db.add(InventoryTransaction(
                    workspace_id=ws_id,
                    product_id=item.product_id,
                    user_id=current_user.id,
                    type="OUT",
                    quantity=item.quantity,
                    reference_type="order",
                    reference_id=order.id,
                    note=f"Order {order.id} completed",
                    created_at=now
                ))

            order_profit = _resolve_order_net_profit(order)
            if order.net_profit is None:
                order.net_profit = order_profit

            for pay in order.payments:
                if pay.status == "Unpaid":
                    pay.status = "Paid"
                    pay.paid_at = now

            cust = db.query(Customer).filter(Customer.workspace_id == ws_id, Customer.id == order.customer_id).first()
            if cust:
                cust.total_spending = float(cust.total_spending or 0) + float(order.final_amount)
                cust.total_orders = (cust.total_orders or 0) + 1
                cust.last_purchase_date = now
                needs_rfm_recompute = True

            daily = db.query(RevenueDaily).filter(
                RevenueDaily.workspace_id == ws_id, RevenueDaily.date == order_day
            ).first()
            if daily:
                daily.total_revenue = float(daily.total_revenue or 0) + float(order.final_amount)
                daily.total_profit = float(daily.total_profit or 0) + order_profit
                daily.total_orders = (daily.total_orders or 0) + 1
                daily.updated_at = now
            else:
                db.add(RevenueDaily(
                    workspace_id=ws_id,
                    date=order_day,
                    total_revenue=float(order.final_amount),
                    total_profit=order_profit,
                    total_orders=1,
                    created_at=now,
                    updated_at=now
                ))

        elif new_status == "Refunded" and old_status == "Completed":
            for item in order.items:
                product = db.query(Product).filter(Product.workspace_id == ws_id, Product.id == item.product_id).with_for_update().first()
                if product:
                    product.stock_quantity += item.quantity
                    if product.status == "Out of Stock" and product.stock_quantity > 0:
                        product.status = "Active"

                db.add(InventoryTransaction(
                    workspace_id=ws_id,
                    product_id=item.product_id,
                    user_id=current_user.id,
                    type="IN",
                    quantity=item.quantity,
                    reference_type="order",
                    reference_id=order.id,
                    note=f"Order {order.id} refunded - Restock",
                    created_at=now
                ))

            order_profit = _resolve_order_net_profit(order)

            for pay in order.payments:
                pay.status = "Refunded"

            cust = db.query(Customer).filter(Customer.workspace_id == ws_id, Customer.id == order.customer_id).first()
            if cust:
                cust.total_spending = max(0.0, float(cust.total_spending or 0) - float(order.final_amount))
                cust.total_orders = max(0, (cust.total_orders or 0) - 1)
                needs_rfm_recompute = True

            daily = db.query(RevenueDaily).filter(
                RevenueDaily.workspace_id == ws_id, RevenueDaily.date == order_day
            ).first()
            if daily:
                daily.total_revenue = float(daily.total_revenue or 0) - float(order.final_amount)
                daily.total_profit = float(daily.total_profit or 0) - order_profit
                daily.total_orders = max(0, (daily.total_orders or 0) - 1)
                daily.updated_at = now

        order.status = new_status
        order.updated_at = now
        db.commit()

        # Closed-Loop: Automatically recompute customer RFM segmentation on Completed / Refunded
        if needs_rfm_recompute:
            RfmService.recompute_for_customer(db, order.customer_id, workspace_id=ws_id)

        if new_status == "Cancelled":
            ActivityLogger.log(
                db=db,
                user_id=current_user.id,
                workspace_id=ws_id,
                action="order.cancelled",
                subject_type="order",
                subject_id=order.id,
                description=f"Cancelled Order #{order.id} ({int(float(order.final_amount)):,}₫)".replace(",", "."),
                metadata={"old_status": old_status, "final_amount": float(order.final_amount)}
            )
        elif new_status == "Refunded":
            ActivityLogger.log(
                db=db,
                user_id=current_user.id,
                workspace_id=ws_id,
                action="order.refunded",
                subject_type="order",
                subject_id=order.id,
                description=f"Refunded Order #{order.id} ({int(float(order.final_amount)):,}₫)".replace(",", "."),
                metadata={"old_status": old_status, "final_amount": float(order.final_amount)}
            )

        return {"message": f"Order status updated to {new_status}"}
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=422, detail=f"Error updating order: {str(e)}")

@router.get("/reference/customers")
def get_reference_customers(
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    customers = db.query(Customer.id, Customer.name, Customer.phone).filter(Customer.workspace_id == ws_id).order_by(desc(Customer.id)).all()
    return [{"id": c.id, "name": c.name, "phone": c.phone} for c in customers]

@router.get("/reference/promotions")
def get_reference_promotions(
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    now = datetime.utcnow()
    promos = db.query(Promotion.id, Promotion.name, Promotion.discount_type, Promotion.discount_value)\
        .filter(Promotion.workspace_id == ws_id, Promotion.status == "Active", Promotion.start_date <= now, Promotion.end_date >= now).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "discount_type": p.discount_type,
            "discount_value": float(p.discount_value)
        }
        for p in promos
    ]
