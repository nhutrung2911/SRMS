from datetime import datetime, date
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from app.database import get_db
from app.models import (
    Order, OrderDetail, Product, Customer, Promotion, Payment,
    InventoryTransaction, RevenueDaily, User
)
from app.permissions import require_permission, PermissionService
from app.auth import get_current_user
from app.schemas import OrderCreateRequest, OrderUpdateRequest
from app.services.activity_logger import ActivityLogger

router = APIRouter(prefix="/api", tags=["Orders"])

@router.get("/orders")
def list_orders(
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    orders = db.query(
        Order.id,
        Order.customer_id,
        Order.staff_id,
        Order.total_amount,
        Order.discount_amount,
        Order.final_amount,
        Order.status,
        Order.order_date,
        Order.created_at,
        Order.updated_at,
        Customer.name.label("customer_name")
    ).join(Customer, Order.customer_id == Customer.id)\
     .order_by(desc(Order.order_date)).all()

    return [
        {
            "id": o.id,
            "customer_id": o.customer_id,
            "staff_id": o.staff_id,
            "total_amount": float(o.total_amount or 0),
            "discount_amount": float(o.discount_amount or 0),
            "final_amount": float(o.final_amount or 0),
            "status": o.status,
            "order_date": o.order_date.isoformat() if o.order_date else None,
            "created_at": o.created_at.isoformat() if o.created_at else None,
            "updated_at": o.updated_at.isoformat() if o.updated_at else None,
            "customer_name": o.customer_name
        }
        for o in orders
    ]

@router.get("/orders/{order_id}")
def get_order_detail(
    order_id: int,
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(Order.id == order_id).first()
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
        "total_amount": float(order.total_amount or 0),
        "discount_amount": float(order.discount_amount or 0),
        "final_amount": float(order.final_amount or 0),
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

    customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    total_amount = 0.0
    total_discount = 0.0
    final_amount = 0.0
    items_to_create = []

    now = datetime.utcnow()

    for item in payload.items:
        product = db.query(Product).filter(Product.id == item.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail=f"Product ID {item.product_id} not found.")

        unit_price = float(product.current_price)
        item_total_before_discount = unit_price * item.quantity
        item_discount = 0.0

        if item.promotion_id:
            promo = db.query(Promotion).filter(Promotion.id == item.promotion_id).first()
            if promo and promo.status == "Active" and promo.start_date <= now <= promo.end_date:
                if promo.discount_type == "PERCENT":
                    item_discount = item_total_before_discount * (float(promo.discount_value) / 100.0)
                else:
                    item_discount = float(promo.discount_value) * item.quantity

        item_total = item_total_before_discount - item_discount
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

    order = Order(
        customer_id=customer.id,
        staff_id=current_user.id,
        total_amount=total_amount,
        discount_amount=total_discount,
        final_amount=final_amount,
        status="Pending",
        order_date=now,
        created_at=now,
        updated_at=now
    )
    db.add(order)
    db.flush()

    for item_data in items_to_create:
        detail = OrderDetail(
            order_id=order.id,
            **item_data
        )
        db.add(detail)

    payment = Payment(
        order_id=order.id,
        payment_method=payload.payment_method,
        amount=final_amount,
        status="Unpaid",
        created_at=now
    )
    db.add(payment)
    db.commit()

    return {"message": "Order created successfully", "id": order.id}

@router.put("/orders/{order_id}")
def update_order_status(
    order_id: int,
    payload: OrderUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(Order.id == order_id).first()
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

    now = datetime.utcnow()
    order_day = order.order_date.date() if order.order_date else date.today()

    try:
        # Transition TO Completed
        if new_status == "Completed" and old_status != "Completed":
            total_profit = 0.0

            for item in order.items:
                product = db.query(Product).filter(Product.id == item.product_id).with_for_update().first()
                if product.stock_quantity < item.quantity:
                    raise HTTPException(
                        status_code=422,
                        detail=f"Insufficient stock for product: {product.name}. Requested: {item.quantity}, Available: {product.stock_quantity}"
                    )

                product.stock_quantity -= item.quantity
                it = InventoryTransaction(
                    product_id=item.product_id,
                    user_id=current_user.id,
                    type="OUT",
                    quantity=item.quantity,
                    reference_type="order",
                    reference_id=order.id,
                    note=f"Order {order.id} completed",
                    created_at=now
                )
                db.add(it)
                total_profit += float(item.profit or 0)

            # Update customer metrics
            cust = db.query(Customer).filter(Customer.id == order.customer_id).first()
            if cust:
                cust.total_spending = float(cust.total_spending or 0) + float(order.final_amount)
                cust.total_orders = (cust.total_orders or 0) + 1
                cust.last_purchase_date = now

            # Update RevenueDaily
            daily = db.query(RevenueDaily).filter(RevenueDaily.date == order_day).first()
            if daily:
                daily.total_revenue = float(daily.total_revenue or 0) + float(order.final_amount)
                daily.total_profit = float(daily.total_profit or 0) + total_profit
                daily.total_orders = (daily.total_orders or 0) + 1
                daily.updated_at = now
            else:
                daily = RevenueDaily(
                    date=order_day,
                    total_revenue=float(order.final_amount),
                    total_profit=total_profit,
                    total_orders=1,
                    created_at=now,
                    updated_at=now
                )
                db.add(daily)

        # Transition TO Refunded from Completed
        if new_status == "Refunded" and old_status == "Completed":
            total_profit = 0.0

            for item in order.items:
                product = db.query(Product).filter(Product.id == item.product_id).first()
                product.stock_quantity += item.quantity

                it = InventoryTransaction(
                    product_id=item.product_id,
                    user_id=current_user.id,
                    type="IN",
                    quantity=item.quantity,
                    reference_type="order",
                    reference_id=order.id,
                    note=f"Order {order.id} refunded - Restock",
                    created_at=now
                )
                db.add(it)
                total_profit += float(item.profit or 0)

            # Revert customer metrics
            cust = db.query(Customer).filter(Customer.id == order.customer_id).first()
            if cust:
                cust.total_spending = max(0.0, float(cust.total_spending or 0) - float(order.final_amount))
                cust.total_orders = max(0, (cust.total_orders or 0) - 1)

            # Revert RevenueDaily
            daily = db.query(RevenueDaily).filter(RevenueDaily.date == order_day).first()
            if daily:
                daily.total_revenue = float(daily.total_revenue or 0) - float(order.final_amount)
                daily.total_profit = float(daily.total_profit or 0) - total_profit
                daily.total_orders = max(0, (daily.total_orders or 0) - 1)
                daily.updated_at = now

        order.status = new_status
        order.updated_at = now
        db.commit()

        if new_status == "Cancelled":
            ActivityLogger.log(
                db=db,
                user_id=current_user.id,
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
    customers = db.query(Customer.id, Customer.name, Customer.phone).all()
    return [{"id": c.id, "name": c.name, "phone": c.phone} for c in customers]

@router.get("/reference/promotions")
def get_reference_promotions(
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    now = datetime.utcnow()
    promos = db.query(Promotion.id, Promotion.name, Promotion.discount_type, Promotion.discount_value)\
        .filter(Promotion.status == "Active", Promotion.start_date <= now, Promotion.end_date >= now).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "discount_type": p.discount_type,
            "discount_value": float(p.discount_value)
        }
        for p in promos
    ]
