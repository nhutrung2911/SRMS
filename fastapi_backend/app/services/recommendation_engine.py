import math
import re
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.models import (
    Recommendation, Product, Customer, CustomerSegment, Order, OrderDetail,
    PriceHistory, InventoryTransaction, Promotion, PromotionProduct, Notification, User, Workspace
)
from app.database import QUARANTINE_WORKSPACE_SLUG, QUARANTINE_WORKSPACE_PLAN
from app.tenant import require_workspace_id, tenant_context

class RecommendationEngine:
    """
    Closed-Loop AI Recommendation Engine:
    1. Dynamically scans Inventory, Pricing Margins, Promotions, and RFM Churn to generate actionable recommendations.
    2. Executes real database mutations on 1-click Apply (Price update, Restock transaction, or Promotion campaign creation).
    3. Measures Post-Action Impact (7-day daily average Before vs After execution).
    """

    @classmethod
    def generate_for_all(cls, db: Session, workspace_id: Optional[int] = None) -> dict:
        """
        Background-job-safe entrypoint:
        - If workspace_id is provided, generates recommendations strictly for that workspace.
        - If workspace_id is None, iterates every active non-quarantined workspace sequentially
          inside its own isolated tenant_context(ws.id).
        """
        if workspace_id is not None:
            return cls._generate_for_workspace(db, int(workspace_id))

        workspaces = (
            db.query(Workspace)
            .filter(
                Workspace.slug != QUARANTINE_WORKSPACE_SLUG,
                Workspace.plan != QUARANTINE_WORKSPACE_PLAN,
            )
            .order_by(Workspace.id.asc())
            .all()
        )
        total_created = 0
        per_workspace: dict[int, dict] = {}
        for ws in workspaces:
            res = cls._generate_for_workspace(db, int(ws.id))
            per_workspace[int(ws.id)] = res
            total_created += int(res.get("created", 0))
        return {
            "workspaces_processed": len(workspaces),
            "created": total_created,
            "per_workspace": per_workspace,
        }

    @classmethod
    def generate_recommendations(cls, db: Session, workspace_id: Optional[int] = None) -> dict:
        if workspace_id is None:
            return cls.generate_for_all(db, workspace_id=None)
        return cls._generate_for_workspace(db, int(workspace_id))

    @classmethod
    def _generate_for_workspace(cls, db: Session, ws_id: int) -> dict:
        now = datetime.utcnow()
        thirty_days_ago = now - timedelta(days=30)

        with tenant_context(ws_id):
            return cls._generate_for_workspace_scoped(db, ws_id, now, thirty_days_ago)

    @classmethod
    def _generate_for_workspace_scoped(cls, db: Session, ws_id: int, now: datetime, thirty_days_ago: datetime) -> dict:
        # Existing Pending recommendations set to prevent duplicate spam
        pending_keys = {
            (r.type.lower(), r.target_type.lower(), r.target_id)
            for r in db.query(Recommendation).filter(
                Recommendation.workspace_id == ws_id, Recommendation.status == "Pending"
            ).all()
        }

        # Sales velocity in last 30 days
        velocities = dict(
            db.query(
                OrderDetail.product_id,
                func.sum(OrderDetail.quantity).label("sold_qty")
            ).join(Order, OrderDetail.order_id == Order.id)
             .filter(Order.workspace_id == ws_id, Order.status == "Completed", Order.order_date >= thirty_days_ago)
             .group_by(OrderDetail.product_id).all()
        )

        products = db.query(Product).filter(Product.workspace_id == ws_id, Product.status == "Active").all()
        created_count = 0

        # Rule 1: Critical Stockout Prevention (Inventory)
        stockout_candidates = []
        for p in products:
            sold_30 = float(velocities.get(p.id, 0))
            vel = sold_30 / 30.0
            days_rem = (p.stock_quantity / vel) if vel > 0 else (0 if p.stock_quantity == 0 else 999)
            if p.stock_quantity <= p.reorder_level or days_rem <= 10:
                stockout_candidates.append((days_rem, p, vel, int(sold_30)))

        stockout_candidates.sort(key=lambda x: x[0])
        for days_rem, p, vel, sold_30 in stockout_candidates[:3]:
            key = ("inventory", "product", p.id)
            if key in pending_keys:
                continue
            restock_qty = max(int(p.reorder_level * 2), int(math.ceil(vel * 30)), 50)
            db.add(Recommendation(
                workspace_id=ws_id,
                type="Inventory",
                target_type="product",
                target_id=p.id,
                reason=f"Current stock ({p.stock_quantity} units) is at or below reorder threshold ({p.reorder_level} units), projected to run out in ~{int(days_rem)} days ({vel:.1f} units/day).",
                recommended_action=f"Restock {restock_qty} units immediately to prevent stockout",
                action_payload={"action_type": "restock_inventory", "quantity": restock_qty},
                status="Pending",
                generated_at=now,
            ))
            pending_keys.add(key)
            created_count += 1

        # Rule 2: Dead-Stock Clearance Campaign (Promotion)
        deadstock_candidates = []
        for p in products:
            sold_30 = float(velocities.get(p.id, 0))
            vel = sold_30 / 30.0
            curr_p = float(p.current_price or 0)
            cost_p = float(p.cost_price or 0)
            margin = ((curr_p - cost_p) / curr_p * 100) if curr_p > 0 else 0
            if p.stock_quantity >= 150 and vel <= 0.25 and margin >= 20:
                deadstock_candidates.append((p.stock_quantity, p, vel, margin))

        deadstock_candidates.sort(key=lambda x: x[0], reverse=True)
        for _, p, vel, margin in deadstock_candidates[:2]:
            key = ("promotion", "product", p.id)
            if key in pending_keys:
                continue
            disc_pct = min(20, max(10, int(margin - 12)))
            db.add(Recommendation(
                workspace_id=ws_id,
                type="Promotion",
                target_type="product",
                target_id=p.id,
                reason=f"Excess on-hand stock ({p.stock_quantity} units) with low 30-day velocity ({vel:.2f} units/day). Current gross margin stands at {margin:.1f}%.",
                recommended_action=f"Launch {disc_pct}% clearance promotion for 14 days",
                action_payload={"action_type": "create_promotion", "discount_percent": disc_pct, "duration_days": 14},
                status="Pending",
                generated_at=now,
            ))
            pending_keys.add(key)
            created_count += 1

        # Rule 3: Margin Optimization on High-Velocity Products (Pricing)
        pricing_candidates = []
        for p in products:
            sold_30 = float(velocities.get(p.id, 0))
            vel = sold_30 / 30.0
            curr_p = float(p.current_price or 0)
            cost_p = float(p.cost_price or 0)
            margin = ((curr_p - cost_p) / curr_p * 100) if curr_p > 0 else 0
            if vel >= 1.0 and 15 <= margin <= 35:
                pricing_candidates.append((vel, p, margin))

        pricing_candidates.sort(key=lambda x: x[0], reverse=True)
        for vel, p, margin in pricing_candidates[:2]:
            key = ("pricing", "product", p.id)
            if key in pending_keys:
                continue
            db.add(Recommendation(
                workspace_id=ws_id,
                type="Pricing",
                target_type="product",
                target_id=p.id,
                reason=f"High-velocity flagship SKU ({vel:.1f} units/day) with room for unit margin expansion (currently {margin:.1f}%).",
                recommended_action="Increase base price by 5% to maximize gross profit margin",
                action_payload={"action_type": "adjust_price", "change_percent": 5},
                status="Pending",
                generated_at=now,
            ))
            pending_keys.add(key)
            created_count += 1

        # Rule 4: High-Value At-Risk Customer Retention (Customer)
        at_risk_customers = db.query(Customer, CustomerSegment)\
            .join(CustomerSegment, Customer.id == CustomerSegment.customer_id)\
            .filter(Customer.workspace_id == ws_id, CustomerSegment.workspace_id == ws_id, CustomerSegment.segment_name == "At Risk")\
            .order_by(desc(Customer.total_spending)).limit(2).all()

        for cust, seg in at_risk_customers:
            key = ("customer", "customer", cust.id)
            if key in pending_keys:
                continue
            days_absent = (now - cust.last_purchase_date).days if cust.last_purchase_date else 90
            spent_fmt = f"₫{int(float(cust.total_spending or 0)):,}"
            db.add(Recommendation(
                workspace_id=ws_id,
                type="Customer",
                target_type="customer",
                target_id=cust.id,
                reason=f"High-LTV buyer ({spent_fmt} total spend, {cust.total_orders} orders) has not purchased in {days_absent} days (At-Risk cohort).",
                recommended_action="Create 15% VIP Win-Back campaign for 7 days",
                action_payload={"action_type": "winback_promotion", "discount_percent": 15, "duration_days": 7},
                status="Pending",
                generated_at=now,
            ))
            pending_keys.add(key)
            created_count += 1

        if created_count > 0:
            db.add(Notification(
                workspace_id=ws_id,
                type="recommendation",
                severity="info",
                title=f"Ledger scan generated {created_count} new optimization action(s)",
                message="Evaluated warehouse velocity, SKU margins, and RFM cohorts.",
                target_page="ai-recommendations",
                created_at=now,
            ))

        db.commit()
        return {"generated": created_count}

    @classmethod
    def execute_recommendation(cls, db: Session, rec: Recommendation, user: User) -> Dict[str, Any]:
        """Executes concrete DB changes depending on recommendation payload or legacy action string."""
        now = datetime.utcnow()
        payload = rec.action_payload or {}
        action_type = payload.get("action_type")
        execution_summary = "Marked recommendation as applied"

        # Fallback inference for legacy seeded recommendations without action_payload
        if not action_type:
            r_type = rec.type.lower()
            if r_type == "pricing" and rec.target_type == "product":
                m = re.search(r"(\d+)%", rec.recommended_action or "")
                pct = float(m.group(1)) if m else 5.0
                is_dec = any(w in (rec.recommended_action or "").lower() for w in ["decrease", "reduce", "discount"])
                action_type = "adjust_price"
                payload = {"change_percent": -pct if is_dec else pct}
            elif r_type == "inventory" and rec.target_type == "product":
                m = re.search(r"(\d+)\s*%", rec.recommended_action or "")
                if m and "discount" in (rec.recommended_action or "").lower():
                    action_type = "create_promotion"
                    payload = {"discount_percent": float(m.group(1)), "duration_days": 14}
                else:
                    action_type = "restock_inventory"
                    payload = {"quantity": 100}
            elif r_type in ("promotion", "customer"):
                m = re.search(r"(\d+)%", rec.recommended_action or "")
                pct = float(m.group(1)) if m else 15.0
                action_type = "create_promotion" if r_type == "promotion" else "winback_promotion"
                payload = {"discount_percent": pct, "duration_days": 10}

        if action_type == "adjust_price" and rec.target_type == "product":
            ws_id = int(user.workspace_id or rec.workspace_id or 1)
            product = db.query(Product).filter(Product.workspace_id == ws_id, Product.id == rec.target_id).first()
            if not product:
                raise ValueError("Target product not found.")
            change_pct = float(payload.get("change_percent", 5))
            old_price = float(product.current_price)
            new_price = round(old_price * (1.0 + change_pct / 100.0))
            if new_price < float(product.cost_price):
                new_price = round(float(product.cost_price) * 1.05)

            product.current_price = new_price
            product.updated_at = now
            db.add(PriceHistory(
                workspace_id=ws_id,
                product_id=product.id,
                old_price=old_price,
                new_price=new_price,
                changed_by=user.id,
                reason=f"Applied AI Recommendation #{rec.id}",
                changed_at=now,
            ))
            execution_summary = f"Updated price of {product.name} from {int(old_price):,}₫ to {int(new_price):,}₫"

        elif action_type == "restock_inventory" and rec.target_type == "product":
            ws_id = int(user.workspace_id or rec.workspace_id or 1)
            product = db.query(Product).filter(Product.workspace_id == ws_id, Product.id == rec.target_id).first()
            if not product:
                raise ValueError("Target product not found.")
            qty = int(payload.get("quantity", 100))
            product.stock_quantity += qty
            if product.status == "Out of Stock" and product.stock_quantity > 0:
                product.status = "Active"
            product.updated_at = now
            db.add(InventoryTransaction(
                workspace_id=ws_id,
                product_id=product.id,
                user_id=user.id,
                type="IN",
                quantity=qty,
                reference_type="adjustment",
                reference_id=rec.id,
                note=f"AI Auto-Restock (Rec #{rec.id})",
                created_at=now,
            ))
            execution_summary = f"Restocked +{qty} units for {product.name} (New stock: {product.stock_quantity})"

        elif action_type in ("create_promotion", "winback_promotion"):
            ws_id = int(user.workspace_id or rec.workspace_id or 1)
            disc_pct = float(payload.get("discount_percent", 15))
            duration = int(payload.get("duration_days", 14))
            if rec.target_type == "product":
                prod = db.query(Product).filter(Product.workspace_id == ws_id, Product.id == rec.target_id).first()
                promo_name = f"Clearance {int(disc_pct)}% - {prod.name if prod else f'SKU #{rec.target_id}'}"[:145]
                target_pids = [prod.id] if prod else []
            else:
                cust = db.query(Customer).filter(Customer.workspace_id == ws_id, Customer.id == rec.target_id).first()
                promo_name = f"VIP Win-Back {int(disc_pct)}% ({cust.name if cust else f'Cust #{rec.target_id}'})"[:145]
                top_prods = db.query(Product.id).filter(Product.workspace_id == ws_id, Product.status == "Active").limit(5).all()
                target_pids = [tp.id for tp in top_prods]

            promo = Promotion(
                workspace_id=ws_id,
                name=promo_name,
                discount_type="PERCENT",
                discount_value=disc_pct,
                start_date=now,
                end_date=now + timedelta(days=duration),
                min_order_value=0,
                status="Active",
                created_by=user.id,
                created_at=now,
                updated_at=now,
            )
            db.add(promo)
            db.flush()
            for pid in target_pids:
                db.add(PromotionProduct(promotion_id=promo.id, product_id=pid))
            execution_summary = f"Created active promotion '{promo.name}' (#{promo.id})"

        rec.status = "Applied"
        rec.resolved_at = now
        rec.resolved_by = user.id
        return {"execution_summary": execution_summary}

    @classmethod
    def compute_impact_analysis(cls, db: Session, rec: Recommendation) -> Optional[Dict[str, Any]]:
        if rec.status != "Applied" or not rec.resolved_at or rec.target_type != "product":
            return None

        now = datetime.utcnow()
        days_passed = max(0.0, (now - rec.resolved_at).total_seconds() / 86400.0)
        has_enough_data = days_passed >= 2.0

        before_start = rec.resolved_at - timedelta(days=7)
        before_stats = db.query(
            func.coalesce(func.sum(OrderDetail.total), 0),
            func.coalesce(func.sum(OrderDetail.profit), 0),
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(
             Order.workspace_id == rec.workspace_id,
             OrderDetail.product_id == rec.target_id,
             Order.status == "Completed",
             Order.order_date >= before_start,
             Order.order_date <= rec.resolved_at,
         ).first()

        after_stats = db.query(
            func.coalesce(func.sum(OrderDetail.total), 0),
            func.coalesce(func.sum(OrderDetail.profit), 0),
        ).join(Order, OrderDetail.order_id == Order.id)\
         .filter(
             Order.workspace_id == rec.workspace_id,
             OrderDetail.product_id == rec.target_id,
             Order.status == "Completed",
             Order.order_date > rec.resolved_at,
             Order.order_date <= now,
         ).first()

        before_rev_avg = float(before_stats[0]) / 7.0
        before_prof_avg = float(before_stats[1]) / 7.0

        divisor = max(1.0, days_passed)
        after_rev_avg = float(after_stats[0]) / divisor
        after_prof_avg = float(after_stats[1]) / divisor

        rev_change = round(((after_rev_avg - before_rev_avg) / before_rev_avg) * 100, 1) if before_rev_avg > 0 else None
        prof_change = round(((after_prof_avg - before_prof_avg) / before_prof_avg) * 100, 1) if before_prof_avg > 0 else None

        return {
            "hasEnoughData": has_enough_data,
            "before": {"revenue": round(before_rev_avg), "profit": round(before_prof_avg)},
            "after": {"revenue": round(after_rev_avg), "profit": round(after_prof_avg)},
            "change": {"revenue": rev_change, "profit": prof_change},
        }
