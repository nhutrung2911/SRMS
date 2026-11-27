from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from app.models import ActivityLog

class ActivityLogger:
    @staticmethod
    def log(
        db: Session,
        user_id: int,
        action: str,
        description: str,
        subject_type: Optional[str] = None,
        subject_id: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ActivityLog:
        record = ActivityLog(
            user_id=user_id,
            action=action,
            subject_type=subject_type,
            subject_id=subject_id,
            description=description,
            metadata_=metadata,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
