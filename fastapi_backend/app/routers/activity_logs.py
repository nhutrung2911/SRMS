from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import ActivityLog, User, Role
from app.permissions import require_permission

router = APIRouter(prefix="/api/activity-logs", tags=["Activity Logs"])

@router.get("")
def list_activity_logs(
    user_id: Optional[int] = Query(None),
    action: Optional[str] = Query(None),
    subject_type: Optional[str] = Query(None),
    from_date: Optional[str] = Query(None, alias="from"),
    to_date: Optional[str] = Query(None, alias="to"),
    page: int = Query(1),
    per_page: int = Query(20),
    current_user: User = Depends(require_permission("activity_logs.view")),
    db: Session = Depends(get_db)
):
    query = db.query(
        ActivityLog.id,
        ActivityLog.user_id,
        User.name.label("user_name"),
        User.email.label("user_email"),
        Role.name.label("user_role"),
        ActivityLog.action,
        ActivityLog.subject_type,
        ActivityLog.subject_id,
        ActivityLog.description,
        ActivityLog.metadata_.label("metadata"),
        ActivityLog.created_at
    ).join(User, ActivityLog.user_id == User.id)\
     .outerjoin(Role, User.role_id == Role.id)

    if user_id:
        query = query.filter(ActivityLog.user_id == user_id)
    if action:
        query = query.filter(ActivityLog.action == action)
    if subject_type:
        query = query.filter(ActivityLog.subject_type == subject_type)
    if from_date:
        query = query.filter(ActivityLog.created_at >= datetime.fromisoformat(from_date))
    if to_date:
        query = query.filter(ActivityLog.created_at <= datetime.fromisoformat(to_date))

    total = query.count()
    rows = query.order_by(desc(ActivityLog.created_at), desc(ActivityLog.id))\
                .offset((page - 1) * per_page).limit(per_page).all()

    data = [
        {
            "id": r.id,
            "user_id": r.user_id,
            "user_name": r.user_name,
            "user_email": r.user_email,
            "user_role": r.user_role,
            "action": r.action,
            "subject_type": r.subject_type,
            "subject_id": r.subject_id,
            "description": r.description,
            "metadata": r.metadata,
            "created_at": r.created_at.isoformat() if r.created_at else None
        }
        for r in rows
    ]

    last_page = (total + per_page - 1) // per_page
    return {
        "current_page": page,
        "data": data,
        "total": total,
        "per_page": per_page,
        "last_page": last_page
    }
