from datetime import datetime, date
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models import SystemSetting, Product, Order, Customer, Recommendation, User
from app.permissions import require_permission
from app.services.activity_logger import ActivityLogger

router = APIRouter(prefix="/api/settings", tags=["Settings"])

DEFAULT_WORKSPACE_SETTINGS = {
    "general": {
        "companyName": "SRMS Omnichannel Store",
        "currency": "VND",
        "timezone": "ICT",
        "dateFormat": "YYYY-MM-DD",
        "defaultReorderLevel": 20,
        "supplierLeadTimeDays": 7,
    },
    "notifications": {
        "lowStock": True,
        "revenueSummary": True,
        "aiRecs": True,
        "weeklyReport": True,
        "atRiskCustomers": True,
    },
    "channels": {
        "Shopee": {"enabled": True, "defaultFeePercent": 14.5},
        "TikTok Shop": {"enabled": True, "defaultFeePercent": 12.0},
        "Website / D2C": {"enabled": True, "defaultFeePercent": 2.5},
        "KiotViet / POS": {"enabled": False, "defaultFeePercent": 0.0},
    },
}

@router.get("")
def get_settings(
    current_user: User = Depends(require_permission("system.manage")),
    db: Session = Depends(get_db)
):
    row = db.query(SystemSetting).filter(SystemSetting.key == "workspace").first()
    stored = row.value if row and isinstance(row.value, dict) else {}

    merged = {
        "general": {**DEFAULT_WORKSPACE_SETTINGS["general"], **stored.get("general", {})},
        "notifications": {**DEFAULT_WORKSPACE_SETTINGS["notifications"], **stored.get("notifications", {})},
        "channels": {**DEFAULT_WORKSPACE_SETTINGS["channels"], **stored.get("channels", {})},
    }

    # Live Database Telemetry for Workspace Usage
    today = date.today()
    month_start = datetime(today.year, today.month, 1)
    products_cnt = db.query(func.count(Product.id)).scalar() or 0
    orders_total = db.query(func.count(Order.id)).scalar() or 0
    orders_month = db.query(func.count(Order.id)).filter(Order.order_date >= month_start).scalar() or 0
    customers_cnt = db.query(func.count(Customer.id)).scalar() or 0
    recs_total = db.query(func.count(Recommendation.id)).scalar() or 0
    users_cnt = db.query(func.count(User.id)).scalar() or 0

    return {
        "settings": merged,
        "telemetry": {
            "products_count": int(products_cnt),
            "orders_total": int(orders_total),
            "orders_this_month": int(orders_month),
            "customers_count": int(customers_cnt),
            "recommendations_count": int(recs_total),
            "users_count": int(users_cnt),
            "updated_at": row.updated_at.isoformat() if row and row.updated_at else None,
        }
    }

@router.put("")
def update_settings(
    payload: dict,
    current_user: User = Depends(require_permission("system.manage")),
    db: Session = Depends(get_db)
):
    now = datetime.utcnow()
    row = db.query(SystemSetting).filter(SystemSetting.key == "workspace").first()
    existing = row.value if row and isinstance(row.value, dict) else {}

    updated_val = {
        "general": {**DEFAULT_WORKSPACE_SETTINGS["general"], **existing.get("general", {}), **payload.get("general", {})},
        "notifications": {**DEFAULT_WORKSPACE_SETTINGS["notifications"], **existing.get("notifications", {}), **payload.get("notifications", {})},
        "channels": {**DEFAULT_WORKSPACE_SETTINGS["channels"], **existing.get("channels", {}), **payload.get("channels", {})},
    }

    if row:
        row.value = updated_val
        row.updated_by = current_user.id
        row.updated_at = now
    else:
        db.add(SystemSetting(
            key="workspace",
            value=updated_val,
            updated_by=current_user.id,
            updated_at=now,
        ))
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="settings.updated",
        subject_type="system",
        subject_id=None,
        description="Updated workspace configuration & channel settings",
        metadata={"companyName": updated_val["general"].get("companyName")}
    )

    return {"message": "Settings saved to database successfully", "settings": updated_val}
