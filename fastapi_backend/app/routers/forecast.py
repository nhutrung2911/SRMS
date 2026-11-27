import math
from datetime import datetime, timedelta, date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, case
from app.database import get_db
from app.models import RevenueDaily, Product, OrderDetail, Order, Customer, CustomerSegment, Promotion, User
from app.permissions import require_permission

router = APIRouter(prefix="/api", tags=["Forecast & Insights"])

@router.get("/forecast")
def get_forecast(
    period: str = Query("next30"),
    current_user: User = Depends(require_permission("forecast.view")),
    db: Session = Depends(get_db)
):
    if period == "next7":
        k_days = 7
    elif period == "nextMonth":
        k_days = 30
    else:
        k_days = 30

    history_rows = db.query(RevenueDaily).order_by(desc(RevenueDaily.date)).limit(30).all()
    history_rows.reverse()

    revenues = [float(r.total_revenue or 0) for r in history_rows]
    n = len(revenues)

    sma = sum(revenues) / n if n > 0 else 0.0

    std_dev = 0.0
    if n >= 2:
        variance = sum((v - sma) ** 2 for v in revenues) / (n - 1)
        std_dev = math.sqrt(variance)

    # 90% Confidence Interval: Z = 1.645
    daily_lower = max(0, round(sma - 1.645 * std_dev))
    daily_upper = round(sma + 1.645 * std_dev)
    daily_forecast = round(sma)

    expected = round(k_days * daily_forecast)
    low = round(k_days * daily_lower)
    high = round(k_days * daily_upper)

    prev_rows = db.query(RevenueDaily).order_by(desc(RevenueDaily.date)).offset(k_days).limit(k_days).all()
    trend = None
    if len(prev_rows) == k_days:
        prev_rev = sum(float(r.total_revenue or 0) for r in prev_rows)
        if prev_rev > 0:
            trend = round(((expected - prev_rev) / prev_rev) * 100, 1)

    chart_points = []
    actual_slice = history_rows[-20:] if len(history_rows) >= 20 else history_rows
    for r in actual_slice:
        chart_points.append({
            "label": r.date.strftime("%b %d"),
            "actual": float(r.total_revenue or 0),
            "forecast": None,
            "lower": None,
            "upper": None
        })

    last_date = actual_slice[-1].date if actual_slice else date.today()

    for i in range(1, k_days + 1):
        future_date = last_date + timedelta(days=i)
        uncertainty = 1 + (i / k_days) * 0.15
        p_lower = max(0, round(sma - 1.645 * std_dev * uncertainty))
        p_upper = round(sma + 1.645 * std_dev * uncertainty)

        chart_points.append({
            "label": future_date.strftime("%b %d"),
            "actual": None,
            "forecast": daily_forecast,
            "lower": p_lower,
            "upper": p_upper
        })

    return {
        "period": period,
        "summary": {
            "expected": expected,
            "low": low,
            "high": high,
            "trend": trend
        },
        "data": chart_points
    }

@router.get("/insights")
def get_insights(
    current_user: User = Depends(require_permission("insights.view")),
    db: Session = Depends(get_db)
):
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    insights = []

    # 1. Inventory risk
    velocities = dict(
        db.query(
            OrderDetail.product_id,
            func.sum(OrderDetail.quantity).label("sold")
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(Order.status == "Completed", Order.order_date >= thirty_days_ago)\
         .group_by(OrderDetail.product_id).all()
    )

    all_products = db.query(Product).all()
    at_risk_p = None
    min_days = 999

    for p in all_products:
        sold = float(velocities.get(p.id, 0))
        vel = round(sold / 30.0, 2)
        days_rem = int(p.stock_quantity / vel) if vel > 0 else (0 if p.stock_quantity == 0 else 999)

        if p.stock_quantity < p.reorder_level or days_rem <= 7:
            if days_rem < min_days:
                min_days = days_rem
                at_risk_p = (p, vel, days_rem, int(sold))

    if at_risk_p:
        p_obj, vel, days_rem, sold_cnt = at_risk_p
        insights.append({
            "id": "INS-INV-01",
            "type": "inventory",
            "title": f"Inventory Risk: {p_obj.name}",
            "description": f"Product {p_obj.sku} is approaching low-stock level. Current stock of {p_obj.stock_quantity} units will last approximately {days_rem} days at current sales velocity.",
            "impact": "high",
            "action": f"Reorder approximately {max(50, p_obj.reorder_level * 2)} units to maintain availability during demand surge.",
            "relatedProduct": str(p_obj.id),
            "evidence": [
                f"Current stock: {p_obj.stock_quantity} units (reorder level: {p_obj.reorder_level})",
                f"Sales velocity: {vel} units/day ({sold_cnt} sold in last 30 days)",
                f"Estimated stockout: ~{days_rem} days at current rate"
            ]
        })

    # 2. Pricing opportunity
    slow_p = None
    for p in all_products:
        sold = float(velocities.get(p.id, 0))
        vel = round(sold / 30.0, 2)
        curr_p = float(p.current_price or 0)
        cost_p = float(p.cost_price or 0)
        margin = round(((curr_p - cost_p) / curr_p) * 100, 1) if curr_p > 0 else 0

        if vel <= 0.2 and p.stock_quantity >= 50 and margin >= 18:
            if not slow_p or p.stock_quantity > slow_p[0].stock_quantity:
                slow_p = (p, vel, margin)

    if slow_p:
        p_obj, vel, margin = slow_p
        insights.append({
            "id": "INS-PRICE-01",
            "type": "pricing",
            "title": f"Pricing Opportunity: {p_obj.name}",
            "description": f"Product {p_obj.sku} has high inventory ({p_obj.stock_quantity} units) and low sales velocity ({vel}/day). Margin remains healthy at {margin}%.",
            "impact": "medium",
            "action": "Consider a 5–8% price reduction or bundle promotion to stimulate demand and reduce inventory holding costs.",
            "relatedProduct": str(p_obj.id),
            "evidence": [
                f"Inventory: {p_obj.stock_quantity} units in stock",
                f"Sales velocity: {vel} units/day over 30 days",
                f"Current profit margin: {margin}% (healthy headroom)"
            ]
        })

    # 3. Customer at-risk insight
    total_cust = db.query(Customer).count()
    at_risk_data = db.query(
        func.count(Customer.id),
        func.coalesce(func.sum(Customer.total_spending), 0),
        func.sum(case((CustomerSegment.is_vip == True, 1), else_=0))
    ).join(CustomerSegment, CustomerSegment.customer_id == Customer.id)\
     .filter(CustomerSegment.segment_name.in_(["At Risk", "Lost"])).first()

    at_risk_count = int(at_risk_data[0] or 0)
    at_risk_spent = float(at_risk_data[1] or 0)
    vip_cnt = int(at_risk_data[2] or 0)
    pct = round((at_risk_count / total_cust) * 100, 1) if total_cust > 0 else 0

    if at_risk_count > 0:
        spent_str = f"{int(at_risk_spent):,}₫".replace(",", ".")
        insights.append({
            "id": "INS-CUST-01",
            "type": "customer",
            "title": "At-Risk Customer Segment Growing",
            "description": f"{at_risk_count} customers ({pct}% of total customer base) are in At-Risk or Lost segments, representing {spent_str} in historical revenue.",
            "impact": "high" if pct >= 10 else "medium",
            "action": "Launch a targeted win-back campaign with personalized offers for high-value at-risk customers.",
            "evidence": [
                f"At-risk segment: {at_risk_count} customers ({pct}% of total base)",
                f"Historical revenue at risk: {spent_str}",
                f"{vip_cnt} VIP/Loyal members in at-risk segment"
            ]
        })

    # 4. Promotion insight
    now = datetime.utcnow()
    promo = db.query(Promotion).filter(Promotion.status == "Active").order_by(desc(Promotion.id)).first()
    if promo:
        val_str = f"{int(promo.discount_value)}%" if promo.discount_type == "PERCENT" else f"{int(promo.discount_value):,}₫".replace(",", ".")
        insights.append({
            "id": "INS-PROMO-01",
            "type": "promotion",
            "title": f"Active Promotion Monitoring: {promo.name}",
            "description": f"Campaign '{promo.name}' is currently running with a {val_str} discount. Ensure margin and inventory are balanced.",
            "impact": "medium",
            "action": "Track daily sales volume and discount efficiency to ensure healthy ROI and avoid cannibalization.",
            "evidence": [
                f"Campaign name: {promo.name}",
                f"Discount level: {val_str}",
                f"Duration: {promo.start_date.strftime('%b %d')} – {promo.end_date.strftime('%b %d')}"
            ]
        })

    return insights
