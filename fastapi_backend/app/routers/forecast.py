import math
from datetime import datetime, timedelta, date
import numpy as np
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, func, case
from app.database import get_db
from app.models import RevenueDaily, Product, OrderDetail, Order, Customer, CustomerSegment, Promotion, User
from app.permissions import require_permission

router = APIRouter(prefix="/api", tags=["Forecast & Insights"])

def _fit_ewma_dow(cal_dates: list[date], revenues: np.ndarray) -> tuple[float, float, dict[int, float]]:
    """Fits EWMA baseline, dampened trend slope, and Day-of-Week factors strictly on a given prefix."""
    n = len(revenues)
    recent_slice = revenues[-30:] if n >= 30 else revenues
    weights = np.exp(np.linspace(-1.0, 0.0, len(recent_slice)))
    weights /= weights.sum()
    ewma_base = float(np.dot(recent_slice, weights))

    slope = 0.0
    if len(recent_slice) >= 7:
        x = np.arange(len(recent_slice), dtype=float)
        poly_slope = float(np.polyfit(x, recent_slice, 1)[0])
        max_drift = ewma_base * 0.015
        slope = max(-max_drift, min(max_drift, poly_slope * 0.35))

    overall_mean = float(revenues.mean())
    dow_buckets: dict[int, list[float]] = {d: [] for d in range(7)}
    for dt_val, rev_val in zip(cal_dates, revenues):
        dow_buckets[dt_val.weekday()].append(float(rev_val))

    dow_factors: dict[int, float] = {}
    for d in range(7):
        if dow_buckets[d] and overall_mean > 0:
            raw_factor = float(np.mean(dow_buckets[d])) / overall_mean
            dow_factors[d] = 0.3 + 0.7 * max(0.5, min(1.8, raw_factor))
        else:
            dow_factors[d] = 1.0

    return ewma_base, slope, dow_factors


@router.get("/forecast")
def get_forecast(
    period: str = Query("next30"),
    current_user: User = Depends(require_permission("forecast.view")),
    db: Session = Depends(get_db)
):
    if period == "next7":
        k_days = 7
    elif period == "nextMonth":
        next_month = (date.today().replace(day=28) + timedelta(days=4)).replace(day=1)
        following = (next_month.replace(day=28) + timedelta(days=4)).replace(day=1)
        k_days = (following - next_month).days
    else:
        k_days = 30

    # Fetch recorded daily revenues and construct a continuous calendar series (zero-filling days with 0 orders)
    today = date.today()
    window_cutoff = today - timedelta(days=90)
    raw_rows = (
        db.query(RevenueDaily)
        .filter(RevenueDaily.date >= window_cutoff)
        .order_by(RevenueDaily.date.asc())
        .all()
    )
    if not raw_rows:
        # Fallback if all historical data is older than 90 days
        raw_rows = db.query(RevenueDaily).order_by(desc(RevenueDaily.date)).limit(60).all()
        raw_rows.reverse()

    if not raw_rows:
        return {
            "period": period,
            "summary": {"expected": 0, "low": 0, "high": 0, "trend": None},
            "data": [],
            "model": "Seasonal EWMA (Zero-Filled + Walk-Forward Backtest)",
            "backtest": {
                "samples": 0,
                "rmse": 0.0,
                "mae": 0.0,
                "lag1_autocorr": 0.0,
                "interval_method": "walk_forward_ar1_prediction_band",
            },
        }

    rev_by_date = {r.date: float(r.total_revenue or 0) for r in raw_rows}
    min_rec_date = min(rev_by_date.keys())
    max_rec_date = max(rev_by_date.keys())

    # Continuous calendar range: fill every missing calendar day (including trailing zero-order days up to yesterday) with 0.0
    end_cal = max(max_rec_date, today - timedelta(days=1)) if max_rec_date >= window_cutoff else max_rec_date
    start_cal = max(min_rec_date, end_cal - timedelta(days=89))

    cal_dates: list[date] = []
    cal_revs: list[float] = []
    cursor_d = start_cal
    while cursor_d <= end_cal:
        cal_dates.append(cursor_d)
        cal_revs.append(rev_by_date.get(cursor_d, 0.0))
        cursor_d += timedelta(days=1)

    revenues = np.array(cal_revs, dtype=float)
    n = len(revenues)

    # Final model fit on full zero-filled series
    ewma_base, slope, dow_factors = _fit_ewma_dow(cal_dates, revenues)

    # Out-of-sample 1-step-ahead walk-forward backtest (no future leakage)
    oos_errors: list[float] = []
    min_train = min(7, max(2, n // 2))
    if n > min_train:
        for t in range(min_train, n):
            b_ewma, b_slope, b_dow = _fit_ewma_dow(cal_dates[:t], revenues[:t])
            pred_t = max(0.0, (b_ewma + b_slope) * b_dow.get(cal_dates[t].weekday(), 1.0))
            oos_errors.append(float(revenues[t] - pred_t))

    if len(oos_errors) >= 2:
        err_arr = np.array(oos_errors, dtype=float)
        oos_rmse = float(np.sqrt(np.mean(err_arr ** 2)))
        oos_mae = float(np.mean(np.abs(err_arr)))
        if len(err_arr) >= 4 and float(np.std(err_arr[:-1])) > 0 and float(np.std(err_arr[1:])) > 0:
            raw_corr = float(np.corrcoef(err_arr[:-1], err_arr[1:])[0, 1])
            rho1 = max(0.0, min(0.85, raw_corr if not math.isnan(raw_corr) else 0.0))
        else:
            rho1 = 0.25
    elif n >= 2:
        oos_rmse = float(np.std(revenues, ddof=1))
        oos_mae = float(np.mean(np.abs(revenues - revenues.mean())))
        rho1 = 0.25
    else:
        oos_rmse = 0.0
        oos_mae = 0.0
        rho1 = 0.0

    chart_points = []
    actual_start = max(0, n - 20)
    for dt_val, rev_val in zip(cal_dates[actual_start:], revenues[actual_start:]):
        chart_points.append({
            "label": dt_val.strftime("%b %d"),
            "actual": float(rev_val),
            "forecast": None,
            "lower": None,
            "upper": None,
        })

    last_date = cal_dates[-1]
    expected_total = 0.0

    for i in range(1, k_days + 1):
        future_date = last_date + timedelta(days=i)
        seasonal_mult = dow_factors.get(future_date.weekday(), 1.0)
        day_pred = max(0.0, (ewma_base + slope * i) * seasonal_mult)

        # Daily backtested prediction band widens gently with horizon h
        horizon_sigma = oos_rmse * math.sqrt(1.0 + 0.02 * (i - 1))
        p_lower = max(0, round(day_pred - 1.645 * horizon_sigma))
        p_upper = round(day_pred + 1.645 * horizon_sigma)
        p_mid = round(day_pred)

        expected_total += p_mid

        chart_points.append({
            "label": future_date.strftime("%b %d"),
            "actual": None,
            "forecast": p_mid,
            "lower": p_lower,
            "upper": p_upper,
        })

    # Cumulative K-day prediction band accounting for AR(1) error correlation across days:
    # Var(sum_{i=1..K} e_i) = sigma^2 * (K + 2 * sum_{d=1..K-1} (K - d) * rho1^d)
    corr_sum = sum((k_days - d) * (rho1 ** d) for d in range(1, k_days))
    period_variance = (oos_rmse ** 2) * (k_days + 2.0 * corr_sum)
    period_sigma = math.sqrt(max(0.0, period_variance))
    low_total = max(0, round(expected_total - 1.645 * period_sigma))
    high_total = round(expected_total + 1.645 * period_sigma)

    # Compare expected vs preceding K continuous calendar days (including 0-order days)
    trend = None
    if n >= k_days:
        prev_rev = float(revenues[-k_days:].sum())
        if prev_rev > 0:
            trend = round(((expected_total - prev_rev) / prev_rev) * 100, 1)

    return {
        "period": period,
        "model": "Seasonal EWMA (Zero-Filled + Walk-Forward Backtest)",
        "summary": {
            "expected": round(expected_total),
            "low": round(low_total),
            "high": round(high_total),
            "trend": trend,
        },
        "backtest": {
            "samples": len(oos_errors),
            "rmse": round(oos_rmse, 2),
            "mae": round(oos_mae, 2),
            "lag1_autocorr": round(rho1, 3),
            "interval_method": "walk_forward_ar1_prediction_band",
        },
        "data": chart_points,
    }

@router.get("/insights")
def get_insights(
    current_user: User = Depends(require_permission("insights.view")),
    db: Session = Depends(get_db)
):
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    insights = []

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
    elif all_products:
        fastest = max(all_products, key=lambda item: float(velocities.get(item.id, 0)))
        sold_cnt = int(velocities.get(fastest.id, 0))
        vel = round(sold_cnt / 30.0, 2)
        days_rem = int(fastest.stock_quantity / vel) if vel > 0 else 999
        insights.append({
            "id": "INS-INV-01",
            "type": "inventory",
            "title": f"Inventory Coverage: {fastest.name}",
            "description": f"Top-selling SKU {fastest.sku} has {fastest.stock_quantity} units in stock, covering ~{days_rem} days at current demand.",
            "impact": "medium" if days_rem <= 45 else "low",
            "action": "Maintain supplier lead-time buffer to avoid unexpected stockouts on best-sellers.",
            "relatedProduct": str(fastest.id),
            "evidence": [
                f"Current stock: {fastest.stock_quantity} units",
                f"Sales velocity: {vel} units/day ({sold_cnt} sold in 30 days)",
                f"Estimated coverage: ~{days_rem} days"
            ]
        })

    # 2. Pricing / Dead-stock opportunity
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
            "action": "Consider a 10–15% clearance promotion or bundle to release tied-up working capital.",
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
            "title": "At-Risk Customer Segment Alert",
            "description": f"{at_risk_count} customers ({pct}% of customer base) are in At-Risk or Lost segments, representing {spent_str} in historical revenue.",
            "impact": "high" if pct >= 10 else "medium",
            "action": "Launch a targeted win-back campaign with personalized offers for high-value at-risk customers.",
            "evidence": [
                f"At-risk segment: {at_risk_count} customers ({pct}% of total base)",
                f"Historical revenue at risk: {spent_str}",
                f"{vip_cnt} VIP/Loyal members in at-risk segment"
            ]
        })

    # 4. Promotion insight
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
