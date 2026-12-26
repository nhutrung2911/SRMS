from datetime import datetime, timedelta, date
from typing import Optional
from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_
from app.database import get_db
from app.models import (
    Order, OrderDetail, Product, Category, Customer, CustomerSegment,
    Promotion, RevenueDaily, User
)
from app.permissions import require_permission

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])

@router.get("/products")
def get_product_analytics(
    current_user: User = Depends(require_permission("product_analytics.view")),
    db: Session = Depends(get_db)
):
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    # 1. Revenue by category
    rev_by_cat = db.query(
        Category.name.label("category"),
        func.sum(OrderDetail.total).label("revenue")
    ).join(Product, OrderDetail.product_id == Product.id)\
     .join(Category, Product.category_id == Category.id)\
     .join(Order, OrderDetail.order_id == Order.id)\
     .filter(Order.status == "Completed")\
     .group_by(Category.id, Category.name)\
     .order_by(desc("revenue")).all()

    # 2. Inventory Health (sales velocity last 30 days)
    velocities = dict(
        db.query(
            OrderDetail.product_id,
            func.sum(OrderDetail.quantity).label("velocity")
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(Order.status == "Completed", Order.order_date >= thirty_days_ago)\
         .group_by(OrderDetail.product_id).all()
    )

    all_products = db.query(Product.id, Product.name, Product.stock_quantity).all()
    prod_health = []
    for p in all_products:
        vel = float(velocities.get(p.id, 0))
        prod_health.append({
            "id": p.id,
            "name": p.name,
            "stock_quantity": p.stock_quantity,
            "sales_velocity": vel
        })

    fast_moving = sorted(prod_health, key=lambda x: x["sales_velocity"], reverse=True)[:5]
    slow_moving = sorted(prod_health, key=lambda x: (x["sales_velocity"], -x["stock_quantity"]))[:5]

    # 3. Promotion ROI
    promos = db.query(Promotion).all()
    promo_results = []
    for promo in promos:
        details = db.query(
            func.count(func.distinct(Order.id)).label("orders_count"),
            func.coalesce(func.sum(OrderDetail.total), 0).label("revenue"),
            func.coalesce(func.sum(OrderDetail.profit), 0).label("profit")
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(OrderDetail.promotion_id == promo.id, Order.status == "Completed").first()

        rev = float(details[1])
        prof = float(details[2])
        margin = round((prof / rev) * 100, 2) if rev > 0 else 0

        roi_status = "No Data"
        if rev > 0 or prof > 0:
            if prof >= 0:
                roi_status = "Success" if margin >= 10 else "Weak"
            else:
                roi_status = "Failed"

        promo_results.append({
            "id": promo.id,
            "name": promo.name,
            "discount_value": float(promo.discount_value),
            "discount_type": promo.discount_type,
            "status": promo.status,
            "total_orders": int(details[0]),
            "revenue": rev,
            "profit": prof,
            "margin": margin,
            "roi_status": roi_status
        })

    return {
        "revenue_by_category": [{"category": r[0], "revenue": float(r[1])} for r in rev_by_cat],
        "fast_moving": fast_moving,
        "slow_moving": slow_moving,
        "promotion_roi": promo_results
    }

@router.get("/customers")
def get_customer_analytics(
    segment: str = Query("all"),
    search: Optional[str] = Query(None),
    page: int = Query(1),
    per_page: int = Query(15),
    current_user: User = Depends(require_permission("customer_analytics.view")),
    db: Session = Depends(get_db)
):
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)

    total_customers = db.query(Customer).count()
    new_customers = db.query(Customer).filter(Customer.created_at >= thirty_days_ago).count()
    returning_count = db.query(Customer).filter(Customer.total_orders > 1).count()
    vip_count = db.query(CustomerSegment).filter(CustomerSegment.is_vip == True).count()
    at_risk_count = db.query(CustomerSegment).filter(CustomerSegment.segment_name.in_(["At Risk", "Lost"])).count()

    kpis = {
        "total": total_customers,
        "new": new_customers,
        "returning": returning_count,
        "vip": vip_count,
        "at_risk": at_risk_count
    }

    # Segmentation
    seg_records = db.query(
        CustomerSegment.segment_name.label("segment"),
        func.count(Customer.id).label("count"),
        func.coalesce(func.sum(Customer.total_spending), 0).label("revenue")
    ).join(Customer, CustomerSegment.customer_id == Customer.id)\
     .group_by(CustomerSegment.segment_name).all()

    total_seg_cust = sum(s[1] for s in seg_records)
    segmentation = []
    for s in seg_records:
        share = round((s[1] / total_seg_cust) * 100, 1) if total_seg_cust > 0 else 0
        segmentation.append({
            "segment": s[0],
            "count": s[1],
            "revenue": float(s[2]),
            "share": share
        })

    # RFM averages (dialect-portable across MySQL & SQLite)
    now_dt = datetime.utcnow()
    lp_rows = db.query(Customer.last_purchase_date).filter(Customer.last_purchase_date.isnot(None)).all()
    rec_days = [max(0, (now_dt - r[0]).days) for r in lp_rows if r[0]]
    avg_rec = (sum(rec_days) / len(rec_days)) if rec_days else 0.0
    avg_freq = db.query(func.avg(Customer.total_orders)).scalar()
    avg_mon = db.query(func.avg(Customer.total_spending)).scalar()

    rfm_overview = {
        "recency": round(float(avg_rec or 0), 1),
        "frequency": round(float(avg_freq or 0), 1),
        "monetary": round(float(avg_mon or 0), 0)
    }

    # Paginated table
    query = db.query(
        Customer.id,
        Customer.name,
        Customer.email,
        CustomerSegment.segment_name.label("segment"),
        CustomerSegment.is_vip,
        Customer.total_orders.label("orders"),
        Customer.total_spending.label("totalSpent"),
        Customer.last_purchase_date.label("lastPurchase")
    ).outerjoin(CustomerSegment, Customer.id == CustomerSegment.customer_id)

    if search and search.strip():
        like_t = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Customer.name.ilike(like_t),
                Customer.email.ilike(like_t),
                Customer.phone.ilike(like_t),
            )
        )

    if segment != "all":
        seg_map = {
            "champion": "Champions",
            "loyal": "Loyal",
            "potential-loyalist": "Average",
            "new": "Recent",
            "at-risk": "At Risk",
            "lost": "Lost"
        }
        db_seg = seg_map.get(segment, segment)
        query = query.filter(CustomerSegment.segment_name == db_seg)

    total_rows = query.count()
    rows = query.order_by(desc(Customer.total_spending), desc(Customer.id))\
                .offset((page - 1) * per_page).limit(per_page).all()

    data_list = []
    for r in rows:
        spent = float(r.totalSpent or 0)
        orders = int(r.orders or 0)
        aov = round(spent / orders) if orders > 0 else 0

        raw_seg = r.segment or "Recent"
        ui_seg_map = {
            "Champions": "champion",
            "Loyal": "loyal",
            "Average": "potential-loyalist",
            "Recent": "new",
            "At Risk": "at-risk",
            "Lost": "lost"
        }
        ui_seg = ui_seg_map.get(raw_seg, raw_seg.lower().replace(" ", "-"))

        if r.is_vip:
            c_status = "vip"
        elif ui_seg == "lost":
            c_status = "dormant"
        elif ui_seg == "at-risk":
            c_status = "at-risk"
        else:
            c_status = "active"

        last_p = r.lastPurchase.strftime("%Y-%m-%d") if r.lastPurchase else "Never"

        data_list.append({
            "id": r.id,
            "name": r.name,
            "email": r.email,
            "segment": ui_seg,
            "status": c_status,
            "orders": orders,
            "totalSpent": spent,
            "aov": aov,
            "clv": spent,
            "lastPurchase": last_p
        })

    last_page = (total_rows + per_page - 1) // per_page
    return {
        "kpis": kpis,
        "segmentation": segmentation,
        "rfm_overview": rfm_overview,
        "customers": {
            "current_page": page,
            "data": data_list,
            "total": total_rows,
            "per_page": per_page,
            "last_page": last_page
        }
    }

@router.get("/revenue")
def get_revenue_analytics(
    range: str = Query("30_days"),
    current_user: User = Depends(require_permission("revenue_analytics.view")),
    db: Session = Depends(get_db)
):
    days = 30
    if range == "7_days":
        days = 7
    elif range == "90_days":
        days = 90
    elif range == "year":
        days = 365

    today = date.today()
    latest_date_rec = db.query(func.max(RevenueDaily.date)).filter(RevenueDaily.total_orders > 0).scalar()
    if not latest_date_rec:
        latest_date_rec = db.query(func.max(RevenueDaily.date)).scalar()
    anchor = latest_date_rec if latest_date_rec else today

    start_curr = anchor - timedelta(days=days - 1)
    start_prev = start_curr - timedelta(days=days)
    end_prev = start_curr - timedelta(days=1)

    curr_stats = db.query(
        func.coalesce(func.sum(RevenueDaily.total_revenue), 0),
        func.coalesce(func.sum(RevenueDaily.total_profit), 0),
        func.coalesce(func.sum(RevenueDaily.total_orders), 0),
    ).filter(RevenueDaily.date >= start_curr, RevenueDaily.date <= anchor).first()

    prev_stats = db.query(
        func.coalesce(func.sum(RevenueDaily.total_revenue), 0),
        func.coalesce(func.sum(RevenueDaily.total_profit), 0),
        func.coalesce(func.sum(RevenueDaily.total_orders), 0),
    ).filter(RevenueDaily.date >= start_prev, RevenueDaily.date <= end_prev).first()

    revenue = float(curr_stats[0])
    profit = float(curr_stats[1])
    orders = int(curr_stats[2])
    margin = round((profit / revenue) * 100, 1) if revenue > 0 else 0

    prev_rev = float(prev_stats[0])
    prev_prof = float(prev_stats[1])
    prev_ord = int(prev_stats[2])
    prev_margin = round((prev_prof / prev_rev) * 100, 1) if prev_rev > 0 else 0

    def calc_growth(curr, prev):
        if prev > 0:
            return round(((curr - prev) / prev) * 100, 1)
        return None

    revenue_growth = calc_growth(revenue, prev_rev)
    profit_growth = calc_growth(profit, prev_prof)
    orders_growth = calc_growth(orders, prev_ord)
    margin_diff = round(margin - prev_margin, 1) if prev_rev > 0 else None

    kpis = [
        {
            "id": "revenue",
            "label": "Total Revenue",
            "value": f"₫{int(revenue):,}₫".replace(",", "."),
            "rawValue": revenue,
            "change": revenue_growth,
            "direction": "flat" if revenue_growth is None else ("up" if revenue_growth >= 0 else "down"),
            "sublabel": "vs previous period",
            "format": "currency"
        },
        {
            "id": "profit",
            "label": "Gross Profit",
            "value": f"₫{int(profit):,}₫".replace(",", "."),
            "rawValue": profit,
            "change": profit_growth,
            "direction": "flat" if profit_growth is None else ("up" if profit_growth >= 0 else "down"),
            "sublabel": "vs previous period",
            "format": "currency"
        },
        {
            "id": "margin",
            "label": "Profit Margin",
            "value": f"{margin}%",
            "rawValue": margin,
            "change": margin_diff,
            "direction": "flat" if margin_diff is None else ("up" if margin_diff >= 0 else "down"),
            "sublabel": "vs previous period",
            "format": "percent"
        },
        {
            "id": "orders",
            "label": "Total Orders",
            "value": f"{orders:,}".replace(",", "."),
            "rawValue": orders,
            "change": orders_growth,
            "direction": "flat" if orders_growth is None else ("up" if orders_growth >= 0 else "down"),
            "sublabel": "vs previous period",
            "format": "number"
        },
        {
            "id": "growth",
            "label": "Revenue Growth",
            "value": (f"+{revenue_growth}%" if revenue_growth >= 0 else f"{revenue_growth}%") if revenue_growth is not None else "N/A",
            "rawValue": revenue_growth,
            "change": revenue_growth,
            "direction": "flat" if revenue_growth is None else ("up" if revenue_growth >= 0 else "down"),
            "sublabel": "period acceleration",
            "format": "percent"
        }
    ]

    # Monthly trend (dialect-portable across MySQL & SQLite)
    daily_all = db.query(RevenueDaily).order_by(RevenueDaily.date.asc()).all()
    month_buckets: dict[str, list[float]] = {}
    for rd in daily_all:
        ym = rd.date.strftime("%Y-%m")
        if ym not in month_buckets:
            month_buckets[ym] = [0.0, 0.0, 0]
        month_buckets[ym][0] += float(rd.total_revenue or 0)
        month_buckets[ym][1] += float(rd.total_profit or 0)
        month_buckets[ym][2] += int(rd.total_orders or 0)

    monthly_trend = []
    for ym in sorted(month_buckets.keys()):
        dt = datetime.strptime(ym, "%Y-%m")
        rev_v, prof_v, ord_v = month_buckets[ym]
        monthly_trend.append({
            "label": dt.strftime("%b %y"),
            "year_month": ym,
            "revenue": rev_v,
            "profit": prof_v,
            "orders": int(ord_v)
        })

    # Category revenue
    category_colors = ["#1E66F3", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899", "#06B6D4", "#64748B"]
    cat_rows = db.query(
        Category.name.label("category"),
        func.sum(OrderDetail.total).label("revenue")
    ).join(Product, OrderDetail.product_id == Product.id)\
     .join(Category, Product.category_id == Category.id)\
     .join(Order, OrderDetail.order_id == Order.id)\
     .filter(Order.status == "Completed")\
     .group_by(Category.id, Category.name)\
     .order_by(desc("revenue")).all()

    category_revenue = [
        {
            "category": c[0],
            "revenue": float(c[1]),
            "color": category_colors[i % len(category_colors)]
        }
        for i, c in enumerate(cat_rows)
    ]

    # Segment revenue
    seg_colors = {
        "Champions": "#1E66F3",
        "Loyal": "#10B981",
        "Potential Loyalists": "#F59E0B",
        "Average": "#F59E0B",
        "Recent": "#3B82F6",
        "At Risk": "#EF4444",
        "Lost": "#64748B"
    }
    seg_rows = db.query(
        CustomerSegment.segment_name.label("segment"),
        func.sum(Customer.total_spending).label("revenue")
    ).join(Customer, CustomerSegment.customer_id == Customer.id)\
     .group_by(CustomerSegment.segment_name)\
     .order_by(desc("revenue")).all()

    total_s_rev = sum(float(s[1]) for s in seg_rows)
    segment_revenue = [
        {
            "segment": s[0],
            "revenue": float(s[1]),
            "share": round((float(s[1]) / total_s_rev) * 100, 1) if total_s_rev > 0 else 0,
            "color": seg_colors.get(s[0], "#94A3B8")
        }
        for s in seg_rows
    ]

    # Top products
    top_p = db.query(
        Product.name.label("product"),
        Product.sku,
        func.sum(OrderDetail.total).label("revenue")
    ).join(OrderDetail, OrderDetail.product_id == Product.id)\
     .join(Order, OrderDetail.order_id == Order.id)\
     .filter(Order.status == "Completed")\
     .group_by(Product.id, Product.name, Product.sku)\
     .order_by(desc("revenue")).limit(8).all()

    top_products = [
        {
            "product": p[0],
            "sku": p[1],
            "revenue": float(p[2]),
            "color": "#1E66F3"
        }
        for p in top_p
    ]

    # 6. True Net Profit Waterfall (Gross Revenue -> Discounts -> COGS -> Platform/Shipping/Affiliate Fees -> Net Profit)
    wf_orders = db.query(
        func.coalesce(func.sum(Order.total_amount), 0),
        func.coalesce(func.sum(Order.discount_amount), 0),
        func.coalesce(func.sum(Order.final_amount), 0),
        func.coalesce(func.sum(Order.platform_fee), 0),
        func.coalesce(func.sum(Order.shipping_fee_seller), 0),
        func.coalesce(func.sum(Order.affiliate_fee), 0),
    ).filter(Order.status == "Completed").first()

    wf_cogs_val = db.query(
        func.coalesce(func.sum(OrderDetail.cost_price * OrderDetail.quantity), 0)
    ).join(Order, OrderDetail.order_id == Order.id)\
     .filter(Order.status == "Completed").scalar() or 0

    wf_gross = float(wf_orders[0] or 0)
    wf_disc = float(wf_orders[1] or 0)
    wf_net_rev = float(wf_orders[2] or 0)
    wf_cogs = float(wf_cogs_val or 0)
    wf_plat = float(wf_orders[3] or 0)
    wf_ship = float(wf_orders[4] or 0)
    wf_aff = float(wf_orders[5] or 0)
    wf_net_profit = wf_net_rev - wf_cogs - wf_plat - wf_ship - wf_aff

    profit_waterfall = [
        {"step": "Gross Revenue", "label": "Gross GMV", "amount": round(wf_gross), "type": "total", "color": "#18181B"},
        {"step": "Discounts", "label": "Discounts & Vouchers", "amount": -round(wf_disc), "type": "deduction", "color": "#D97706"},
        {"step": "COGS", "label": "Cost of Goods (COGS)", "amount": -round(wf_cogs), "type": "deduction", "color": "#52525B"},
        {"step": "Platform Fees", "label": "Marketplace Fees", "amount": -round(wf_plat), "type": "deduction", "color": "#E11D48"},
        {"step": "Shipping & Ads", "label": "Shipping & Affiliate", "amount": -round(wf_ship + wf_aff), "type": "deduction", "color": "#BE123C"},
        {"step": "True Net Profit", "label": "True Net Profit", "amount": round(wf_net_profit), "type": "result", "color": "#16A34A" if wf_net_profit >= 0 else "#BE123C"},
    ]

    # 7. Omnichannel Profitability Breakdown
    channel_colors = {
        "Shopee": "#EA580C",
        "TikTok Shop": "#18181B",
        "KiotViet": "#4F46E5",
        "Website / D2C": "#52525B",
        "POS": "#16A34A",
    }
    ch_rows = db.query(
        func.coalesce(Order.channel, "POS").label("channel"),
        func.count(Order.id).label("orders"),
        func.coalesce(func.sum(Order.final_amount), 0).label("revenue"),
        func.coalesce(func.sum(Order.platform_fee + Order.shipping_fee_seller + Order.affiliate_fee), 0).label("fees"),
    ).filter(Order.status == "Completed")\
     .group_by(func.coalesce(Order.channel, "POS"))\
     .order_by(desc("revenue")).all()

    ch_cogs_map = dict(
        db.query(
            func.coalesce(Order.channel, "POS"),
            func.coalesce(func.sum(OrderDetail.cost_price * OrderDetail.quantity), 0)
        ).join(Order, OrderDetail.order_id == Order.id)
         .filter(Order.status == "Completed")
         .group_by(func.coalesce(Order.channel, "POS")).all()
    )

    channel_breakdown = []
    for ch_r in ch_rows:
        ch_name = ch_r[0] or "POS"
        ch_ord = int(ch_r[1] or 0)
        ch_rev = float(ch_r[2] or 0)
        ch_fees = float(ch_r[3] or 0)
        ch_cogs = float(ch_cogs_map.get(ch_name, 0) or 0)
        ch_net = ch_rev - ch_cogs - ch_fees
        channel_breakdown.append({
            "channel": ch_name,
            "orders": ch_ord,
            "revenue": round(ch_rev),
            "cogs": round(ch_cogs),
            "total_fees": round(ch_fees),
            "net_profit": round(ch_net),
            "fee_ratio_pct": round((ch_fees / ch_rev) * 100, 1) if ch_rev > 0 else 0.0,
            "net_margin_pct": round((ch_net / ch_rev) * 100, 1) if ch_rev > 0 else 0.0,
            "color": channel_colors.get(ch_name, "#6366F1"),
        })

    # 8. Hidden Loss-Making Orders (net_profit < 0)
    loss_rows = db.query(Order, Customer.name)\
        .join(Customer, Order.customer_id == Customer.id)\
        .filter(Order.status == "Completed", Order.net_profit.isnot(None), Order.net_profit < 0)\
        .order_by(Order.net_profit.asc()).limit(5).all()

    loss_making_orders = [
        {
            "id": o.id,
            "external_order_code": o.external_order_code,
            "channel": o.channel or "POS",
            "customer_name": c_name,
            "order_date": o.order_date.strftime("%Y-%m-%d") if o.order_date else None,
            "final_amount": round(float(o.final_amount or 0)),
            "total_fees": round(float((o.platform_fee or 0) + (o.shipping_fee_seller or 0) + (o.affiliate_fee or 0))),
            "net_profit": round(float(o.net_profit or 0)),
        }
        for o, c_name in loss_rows
    ]

    return {
        "range": range,
        "kpis": kpis,
        "monthly_trend": monthly_trend,
        "category_revenue": category_revenue,
        "segment_revenue": segment_revenue,
        "top_products": top_products,
        "profit_waterfall": profit_waterfall,
        "channel_breakdown": channel_breakdown,
        "loss_making_orders": loss_making_orders,
    }
