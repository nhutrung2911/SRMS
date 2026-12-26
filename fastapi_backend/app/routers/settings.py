from datetime import datetime, date
import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models import SystemSetting, Workspace, Product, Order, Customer, Recommendation, User
from app.permissions import require_permission
from app.services.activity_logger import ActivityLogger
from app.tenant import require_workspace_id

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
    "payment": {
        "bankBin": "970422",
        "bankName": "MB Bank",
        "accountNo": "0987654321",
        "accountName": "SRMS STORE",
        "template": "compact2",
    },
    "integrations": {
        "geminiApiKey": "",
        "telegramBotToken": "",
        "telegramChatId": "",
    },
}


def _load_merged_settings(db: Session, ws_id: int) -> tuple[dict, SystemSetting | None]:
    row = (
        db.query(SystemSetting)
        .filter(SystemSetting.workspace_id == ws_id, SystemSetting.key == "workspace")
        .first()
    )
    ws = db.query(Workspace).filter(Workspace.id == ws_id).first()
    stored = row.value if row and isinstance(row.value, dict) else {}
    default_general = {
        **DEFAULT_WORKSPACE_SETTINGS["general"],
        **({"companyName": ws.name} if ws and ws.name else {}),
    }
    merged = {
        "general": {**default_general, **stored.get("general", {})},
        "notifications": {**DEFAULT_WORKSPACE_SETTINGS["notifications"], **stored.get("notifications", {})},
        "channels": {**DEFAULT_WORKSPACE_SETTINGS["channels"], **stored.get("channels", {})},
        "payment": {**DEFAULT_WORKSPACE_SETTINGS["payment"], **stored.get("payment", {})},
        "integrations": {**DEFAULT_WORKSPACE_SETTINGS["integrations"], **stored.get("integrations", {})},
    }
    if ws and ws.name and not stored.get("general", {}).get("companyName"):
        merged["general"]["companyName"] = ws.name
    return merged, row


def _sanitize_settings_response(merged: dict) -> dict:
    """
    NEVER return geminiApiKey or telegramBotToken (not even masked) in API responses.
    Only return boolean configured flags + non-secret telegramChatId.
    """
    integ = merged.get("integrations") or {}
    return {
        "general": merged["general"],
        "notifications": merged["notifications"],
        "channels": merged["channels"],
        "payment": merged["payment"],
        "integrations": {
            "geminiApiKeyConfigured": bool(str(integ.get("geminiApiKey") or "").strip()),
            "telegramBotTokenConfigured": bool(str(integ.get("telegramBotToken") or "").strip()),
            "telegramChatId": str(integ.get("telegramChatId") or ""),
        },
    }


@router.get("/vietqr-config")
def get_vietqr_config(
    current_user: User = Depends(require_permission("orders.view")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    merged, _ = _load_merged_settings(db, ws_id)
    return merged["payment"]


@router.get("")
def get_settings(
    current_user: User = Depends(require_permission("system.manage")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    merged, row = _load_merged_settings(db, ws_id)
    safe_settings = _sanitize_settings_response(merged)

    today = date.today()
    month_start = datetime(today.year, today.month, 1)
    products_cnt = db.query(func.count(Product.id)).filter(Product.workspace_id == ws_id).scalar() or 0
    orders_total = db.query(func.count(Order.id)).filter(Order.workspace_id == ws_id).scalar() or 0
    orders_month = db.query(func.count(Order.id)).filter(Order.workspace_id == ws_id, Order.order_date >= month_start).scalar() or 0
    customers_cnt = db.query(func.count(Customer.id)).filter(Customer.workspace_id == ws_id).scalar() or 0
    recs_total = db.query(func.count(Recommendation.id)).filter(Recommendation.workspace_id == ws_id).scalar() or 0
    users_cnt = db.query(func.count(User.id)).filter(User.workspace_id == ws_id).scalar() or 0

    return {
        "settings": safe_settings,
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
    ws_id = require_workspace_id(current_user)
    merged, row = _load_merged_settings(db, ws_id)

    incoming_int = payload.get("integrations") or {}
    cleaned_int = {**merged["integrations"]}
    secret_changes = []

    for secret_k, clear_flag in (
        ("geminiApiKey", "clearGeminiApiKey"),
        ("telegramBotToken", "clearTelegramBotToken"),
    ):
        if incoming_int.get(clear_flag) is True:
            cleaned_int[secret_k] = ""
            secret_changes.append(f"{secret_k}:cleared")
        elif secret_k in incoming_int:
            val = str(incoming_int[secret_k] or "").strip()
            if val and not val.startswith("••••••••"):
                cleaned_int[secret_k] = val
                secret_changes.append(f"{secret_k}:updated")

    if "telegramChatId" in incoming_int:
        cleaned_int["telegramChatId"] = str(incoming_int["telegramChatId"] or "").strip()

    updated_val = {
        "general": {**merged["general"], **(payload.get("general") or {})},
        "notifications": {**merged["notifications"], **(payload.get("notifications") or {})},
        "channels": {**merged["channels"], **(payload.get("channels") or {})},
        "payment": {**merged["payment"], **(payload.get("payment") or {})},
        "integrations": cleaned_int,
    }

    new_company_name = str(updated_val["general"].get("companyName") or "").strip()
    if new_company_name:
        ws = db.query(Workspace).filter(Workspace.id == ws_id).first()
        if ws:
            ws.name = new_company_name[:150]
            ws.updated_at = now

    if row:
        row.value = updated_val
        row.updated_by = current_user.id
        row.updated_at = now
    else:
        db.add(SystemSetting(
            workspace_id=ws_id,
            key="workspace",
            value=updated_val,
            updated_by=current_user.id,
            updated_at=now,
        ))
    db.commit()

    changed_sections = [k for k in ("general", "notifications", "channels", "payment", "integrations") if k in payload]
    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        workspace_id=ws_id,
        action="settings.updated",
        subject_type="settings",
        subject_id=ws_id,
        description=f"Updated workspace settings sections: {', '.join(changed_sections) or 'workspace'}",
        metadata={
            "sections": changed_sections,
            "companyName": updated_val["general"].get("companyName"),
            "secret_events": secret_changes,
        },
    )

    return {
        "message": "Settings saved to database successfully",
        "settings": _sanitize_settings_response(updated_val),
    }


@router.post("/test-telegram")
def test_telegram_alert(
    current_user: User = Depends(require_permission("system.manage")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    merged, _ = _load_merged_settings(db, ws_id)
    token = merged["integrations"].get("telegramBotToken", "").strip()
    chat_id = merged["integrations"].get("telegramChatId", "").strip()
    if not token or not chat_id:
        raise HTTPException(status_code=422, detail="Please enter both Telegram Bot Token and Chat ID first.")

    text_msg = f"SRMS Alert Connected!\nStore: {merged['general'].get('companyName')}\nTested by: {current_user.name}"
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text_msg},
            )
            if resp.status_code != 200:
                raise HTTPException(status_code=400, detail=f"Telegram API error: {resp.text}")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to contact Telegram: {str(exc)}")

    return {"message": "Test alert sent to Telegram successfully!"}
