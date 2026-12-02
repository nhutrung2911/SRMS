from datetime import datetime, timedelta, date
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.database import get_db
from app.models import RevenueDaily, CustomerSegment, User
from app.permissions import require_permission

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

@router.get("/kpis")
def get_kpis(
    type: str = Query("month"),
    current_user: User = Depends(require_permission("dashboard.view")),
    db: Session = Depends(get_db)
):
    today = date.today()
    latest_date_rec = db.query(func.max(RevenueDaily.date)).filter(RevenueDaily.total_orders > 0).scalar()
    if not latest_date_rec:
        latest_date_rec = db.query(func.max(RevenueDaily.date)).scalar()
    anchor_date = latest_date_rec if latest_date_rec else today

    if type == "today":
        start_curr = anchor_date
        end_curr = anchor_date
        start_prev = anchor_date - timedelta(days=1)
        end_prev = anchor_date - timedelta(days=1)
    elif type == "month":
        # Current month
        start_curr = anchor_date.replace(day=1)
        end_curr = anchor_date
        prev_month_anchor = (start_curr - timedelta(days=1))
        start_prev = prev_month_anchor.replace(day=1)
        end_prev = prev_month_anchor
    elif type == "year":
        start_curr = date(anchor_date.year, 1, 1)
        end_curr = anchor_date
        start_prev = date(anchor_date.year - 1, 1, 1)
        end_prev = date(anchor_date.year - 1, 12, 31)
    else:
        # Default 30 days
        start_curr = anchor_date - timedelta(days=30)
        end_curr = anchor_date
        start_prev = anchor_date - timedelta(days=60)
        end_prev = anchor_date - timedelta(days=31)

    curr_stats = db.query(
        func.coalesce(func.sum(RevenueDaily.total_revenue), 0),
        func.coalesce(func.sum(RevenueDaily.total_profit), 0),
        func.coalesce(func.sum(RevenueDaily.total_orders), 0),
    ).filter(RevenueDaily.date >= start_curr, RevenueDaily.date <= end_curr).first()

    prev_stats = db.query(
        func.coalesce(func.sum(RevenueDaily.total_revenue), 0),
        func.coalesce(func.sum(RevenueDaily.total_profit), 0),
        func.coalesce(func.sum(RevenueDaily.total_orders), 0),
    ).filter(RevenueDaily.date >= start_prev, RevenueDaily.date <= end_prev).first()

    current_revenue = float(curr_stats[0])
    current_profit = float(curr_stats[1])
    current_orders = int(curr_stats[2])
    current_aov = current_revenue / current_orders if current_orders > 0 else 0

    prev_revenue = float(prev_stats[0])
    prev_profit = float(prev_stats[1])
    prev_orders = int(prev_stats[2])
    prev_aov = prev_revenue / prev_orders if prev_orders > 0 else 0

    def calc_growth(curr, prev):
        if prev > 0:
            return round(((curr - prev) / prev) * 100, 2)
        return None

    segments = db.query(
        CustomerSegment.segment_name,
        func.count(CustomerSegment.id).label("count")
    ).group_by(CustomerSegment.segment_name).all()

    return {
        "kpis": {
            "revenue": current_revenue,
            "profit": current_profit,
            "orders": current_orders,
            "average_order_value": current_aov,
            "revenue_growth": calc_growth(current_revenue, prev_revenue),
            "profit_growth": calc_growth(current_profit, prev_profit),
            "orders_growth": calc_growth(current_orders, prev_orders),
            "aov_growth": calc_growth(current_aov, prev_aov),
        },
        "customer_segments": [{"segment_name": s[0], "count": s[1]} for s in segments]
    }

@router.get("/chart")
def get_chart_data(
    type: str = Query("30_days"),
    current_user: User = Depends(require_permission("dashboard.view")),
    db: Session = Depends(get_db)
):
    days = 30
    if type == "7_days":
        days = 7
    elif type == "90_days":
        days = 90

    latest_date_rec = db.query(func.max(RevenueDaily.date)).filter(RevenueDaily.total_orders > 0).scalar()
    if not latest_date_rec:
        latest_date_rec = db.query(func.max(RevenueDaily.date)).scalar()
    anchor = latest_date_rec if latest_date_rec else date.today()
    start_date = anchor - timedelta(days=days - 1)

    records = db.query(RevenueDaily).filter(
        RevenueDaily.date >= start_date,
        RevenueDaily.date <= anchor,
        RevenueDaily.total_orders > 0
    ).order_by(RevenueDaily.date.asc()).all()

    points = []
    for r in records:
        points.append({
            "date": r.date.strftime("%Y-%m-%d"),
            "revenue": float(r.total_revenue or 0),
            "profit": float(r.total_profit or 0),
            "orders": int(r.total_orders or 0)
        })

    return points
