from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Recommendation, Product, Customer, User
from app.permissions import require_permission
from app.services.activity_logger import ActivityLogger

router = APIRouter(prefix="/api/recommendations", tags=["Recommendations"])

@router.get("")
def list_recommendations(
    current_user: User = Depends(require_permission("recommendations.view")),
    db: Session = Depends(get_db)
):
    recs = db.query(Recommendation).order_by(desc(Recommendation.id)).all()

    results = []
    for rec in recs:
        priority = "low"
        related_name = "Unknown"
        confidence = 80

        if rec.target_type == "product":
            p = db.query(Product).filter(Product.id == rec.target_id).first()
            if p:
                related_name = p.name
                if rec.type.lower() in ["pricing", "promotion"]:
                    margin = ((float(p.current_price) - float(p.cost_price)) / float(p.current_price)) * 100 if float(p.current_price) > 0 else 0
                    if margin < 15:
                        priority = "high"
                        confidence = 95
                    else:
                        priority = "medium"
                        confidence = 75
                elif rec.type.lower() == "inventory":
                    if p.stock_quantity <= p.reorder_level:
                        priority = "high"
                        confidence = 90
                    else:
                        priority = "medium"
                        confidence = 70
        elif rec.target_type == "customer":
            c = db.query(Customer).filter(Customer.id == rec.target_id).first()
            if c:
                related_name = c.name
                if float(c.total_spending or 0) > 10000000:
                    priority = "high"
                    confidence = 92
                else:
                    priority = "medium"
                    confidence = 65

        ui_status = "pending"
        if rec.status == "Applied":
            ui_status = "applied"
        elif rec.status == "Rejected":
            ui_status = "dismissed"

        results.append({
            "id": str(rec.id),
            "type": rec.type.lower(),
            "title": f"{rec.type} Optimization for {related_name}",
            "reason": rec.reason,
            "action": rec.recommended_action,
            "status": ui_status,
            "priority": priority,
            "confidence": confidence,
            "createdDate": rec.generated_at.strftime("%Y-%m-%d") if rec.generated_at else None,
            "relatedProduct": related_name,
            "impact": priority,
            "impactAnalysis": None
        })

    return results

@router.post("/{rec_id}/apply")
def apply_recommendation(
    rec_id: int,
    payload: Optional[dict] = None,
    current_user: User = Depends(require_permission("recommendations.action")),
    db: Session = Depends(get_db)
):
    rec = db.query(Recommendation).filter(Recommendation.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    if rec.status != "Pending":
        raise HTTPException(status_code=400, detail="Recommendation already processed.")

    rec.status = "Applied"
    rec.resolved_at = datetime.utcnow()
    rec.resolved_by = current_user.id
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="recommendation.applied",
        subject_type="recommendation",
        subject_id=rec.id,
        description=f"Applied AI Recommendation #{rec.id} ({rec.type} - {rec.recommended_action[:50]})",
        metadata={"type": rec.type, "target_type": rec.target_type, "target_id": rec.target_id}
    )

    return {"message": "Recommendation applied successfully", "id": rec.id}

@router.post("/{rec_id}/dismiss")
def dismiss_recommendation(
    rec_id: int,
    payload: Optional[dict] = None,
    current_user: User = Depends(require_permission("recommendations.action")),
    db: Session = Depends(get_db)
):
    rec = db.query(Recommendation).filter(Recommendation.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    if rec.status != "Pending":
        raise HTTPException(status_code=400, detail="Recommendation already processed.")

    rec.status = "Rejected"
    rec.resolved_at = datetime.utcnow()
    rec.resolved_by = current_user.id
    db.commit()

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="recommendation.dismissed",
        subject_type="recommendation",
        subject_id=rec.id,
        description=f"Dismissed AI Recommendation #{rec.id} ({rec.type})",
        metadata={"type": rec.type, "target_type": rec.target_type, "target_id": rec.target_id}
    )

    return {"message": "Recommendation dismissed successfully", "id": rec.id}
