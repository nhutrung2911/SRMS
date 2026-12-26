from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.database import get_db
from app.models import Recommendation, Product, Customer, User
from app.permissions import require_permission
from app.services.activity_logger import ActivityLogger
from app.services.recommendation_engine import RecommendationEngine
from app.tenant import require_workspace_id

router = APIRouter(prefix="/api/recommendations", tags=["Recommendations"])

@router.get("")
def list_recommendations(
    auto_scan: bool = Query(True),
    current_user: User = Depends(require_permission("recommendations.view")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    # Ensure fresh recommendations exist if none are pending
    pending_cnt = db.query(Recommendation).filter(
        Recommendation.workspace_id == ws_id, Recommendation.status == "Pending"
    ).count()
    if auto_scan and pending_cnt == 0:
        RecommendationEngine.generate_recommendations(db, workspace_id=ws_id)

    recs = db.query(Recommendation).filter(Recommendation.workspace_id == ws_id).order_by(desc(Recommendation.id)).all()

    # Preload referenced products and customers in bulk (avoiding N+1)
    prod_ids = {r.target_id for r in recs if r.target_type == "product"}
    cust_ids = {r.target_id for r in recs if r.target_type == "customer"}
    prod_map = {p.id: p for p in db.query(Product).filter(Product.id.in_(prod_ids)).all()} if prod_ids else {}
    cust_map = {c.id: c for c in db.query(Customer).filter(Customer.id.in_(cust_ids)).all()} if cust_ids else {}

    results = []
    for rec in recs:
        priority = "low"
        related_name = "Unknown"
        confidence = 80

        if rec.target_type == "product":
            p = prod_map.get(rec.target_id)
            if p:
                related_name = p.name
                curr_p = float(p.current_price or 0)
                cost_p = float(p.cost_price or 0)
                if rec.type.lower() in ["pricing", "promotion"]:
                    margin = ((curr_p - cost_p) / curr_p) * 100 if curr_p > 0 else 0
                    if margin < 18 or p.stock_quantity >= 200:
                        priority = "high"
                        confidence = 93
                    else:
                        priority = "medium"
                        confidence = 82
                elif rec.type.lower() == "inventory":
                    if p.stock_quantity <= p.reorder_level:
                        priority = "high"
                        confidence = 94
                    else:
                        priority = "medium"
                        confidence = 78
        elif rec.target_type == "customer":
            c = cust_map.get(rec.target_id)
            if c:
                related_name = c.name
                if float(c.total_spending or 0) >= 10_000_000:
                    priority = "high"
                    confidence = 91
                else:
                    priority = "medium"
                    confidence = 75

        ui_status = "pending"
        if rec.status == "Applied":
            ui_status = "applied"
        elif rec.status == "Rejected":
            ui_status = "dismissed"

        impact_analysis = RecommendationEngine.compute_impact_analysis(db, rec) if ui_status == "applied" else None

        results.append({
            "id": str(rec.id),
            "type": rec.type.lower(),
            "targetType": rec.target_type,
            "targetId": str(rec.target_id),
            "title": f"{rec.type} Optimization for {related_name}",
            "reason": rec.reason,
            "action": rec.recommended_action,
            "actionPayload": rec.action_payload,
            "status": ui_status,
            "priority": priority,
            "confidence": confidence,
            "createdDate": rec.generated_at.strftime("%Y-%m-%d") if rec.generated_at else None,
            "relatedProduct": related_name,
            "impact": priority,
            "impactAnalysis": impact_analysis,
        })

    return results

@router.post("/generate")
def scan_and_generate_recommendations(
    current_user: User = Depends(require_permission("recommendations.action")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    from app.services.rfm_service import RfmService
    rfm_stats = RfmService.recompute_all(db, workspace_id=ws_id)
    rec_stats = RecommendationEngine.generate_recommendations(db, workspace_id=ws_id)

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="recommendation.scan",
        subject_type="system",
        subject_id=None,
        description=f"Triggered AI Scan: {rec_stats['generated']} new recommendations, {rfm_stats['updated']} RFM profiles updated",
        metadata={**rfm_stats, **rec_stats}
    )
    return {
        "message": f"Ledger scan complete: {rec_stats['generated']} new recommendations, {rfm_stats['updated']} RFM profiles updated.",
        **rec_stats,
        **rfm_stats,
    }

@router.post("/{rec_id}/apply")
def apply_recommendation(
    rec_id: int,
    payload: Optional[dict] = None,
    current_user: User = Depends(require_permission("recommendations.action")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    rec = db.query(Recommendation).filter(Recommendation.workspace_id == ws_id, Recommendation.id == rec_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found.")
    if rec.status != "Pending":
        raise HTTPException(status_code=400, detail="Recommendation already processed.")

    try:
        exec_info = RecommendationEngine.execute_recommendation(db, rec, current_user)
        db.commit()
    except ValueError as ve:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(ve))
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to execute recommendation: {str(exc)}")

    ActivityLogger.log(
        db=db,
        user_id=current_user.id,
        action="recommendation.applied",
        subject_type="recommendation",
        subject_id=rec.id,
        description=f"Applied AI Recommendation #{rec.id}: {exec_info['execution_summary']}",
        metadata={"type": rec.type, "target_type": rec.target_type, "target_id": rec.target_id, **exec_info}
    )

    return {
        "message": f"Applied successfully: {exec_info['execution_summary']}",
        "execution_summary": exec_info["execution_summary"],
        "id": rec.id
    }

@router.post("/{rec_id}/dismiss")
def dismiss_recommendation(
    rec_id: int,
    payload: Optional[dict] = None,
    current_user: User = Depends(require_permission("recommendations.action")),
    db: Session = Depends(get_db)
):
    ws_id = require_workspace_id(current_user)
    rec = db.query(Recommendation).filter(Recommendation.workspace_id == ws_id, Recommendation.id == rec_id).first()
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
