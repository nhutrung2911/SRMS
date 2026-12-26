from datetime import datetime
from typing import Optional, Tuple
import pandas as pd
from sqlalchemy.orm import Session
from app.models import Customer, CustomerSegment, Notification, Workspace
from app.database import QUARANTINE_WORKSPACE_SLUG, QUARANTINE_WORKSPACE_PLAN
from app.tenant import require_workspace_id, tenant_context


class RfmService:
    """
    Tenant-isolated Dynamic Percentile-Based (Quintile) RFM Segmentation Service.
    """

    @staticmethod
    def classify_segment(r: int, f: int, m: int, has_orders: bool, days_since_created: int = 0) -> Tuple[str, bool]:
        if not has_orders:
            if days_since_created <= 30:
                return ("Recent", False)
            return ("Lost", False)

        if r >= 4 and f >= 4 and m >= 4:
            return ("Champions", True)
        if r <= 2 and (f >= 3 or m >= 4):
            return ("At Risk", m >= 5)
        if r == 1 and f <= 2:
            return ("Lost", False)
        if f >= 3:
            return ("Loyal", m >= 4)
        if r >= 4 and f <= 2:
            return ("Recent", False)
        return ("Average", False)

    @classmethod
    def recalculate_all(cls, db: Session, workspace_id: Optional[int] = None) -> dict:
        """
        Background-job-safe entrypoint:
        - If workspace_id is provided, recalculates RFM strictly for that workspace.
        - If workspace_id is None, iterates every active non-quarantined workspace sequentially
          inside its own isolated tenant_context(ws.id) so distributions never bleed across tenants.
        """
        if workspace_id is not None:
            return cls._recompute_for_workspace(db, int(workspace_id))

        workspaces = (
            db.query(Workspace)
            .filter(
                Workspace.slug != QUARANTINE_WORKSPACE_SLUG,
                Workspace.plan != QUARANTINE_WORKSPACE_PLAN,
            )
            .order_by(Workspace.id.asc())
            .all()
        )
        total_updated = 0
        total_transitions = 0
        per_workspace: dict[int, dict] = {}
        for ws in workspaces:
            res = cls._recompute_for_workspace(db, int(ws.id))
            per_workspace[int(ws.id)] = res
            total_updated += int(res.get("updated", 0))
            total_transitions += int(res.get("at_risk_transitions", 0))
        return {
            "workspaces_processed": len(workspaces),
            "updated": total_updated,
            "at_risk_transitions": total_transitions,
            "per_workspace": per_workspace,
        }

    @classmethod
    def recompute_all(cls, db: Session, workspace_id: Optional[int] = None) -> dict:
        if workspace_id is None:
            return cls.recalculate_all(db, workspace_id=None)
        return cls._recompute_for_workspace(db, int(workspace_id))

    @classmethod
    def _recompute_for_workspace(cls, db: Session, ws_id: int) -> dict:
        now = datetime.utcnow()
        with tenant_context(ws_id):
            customers = db.query(Customer).filter(Customer.workspace_id == ws_id).all()
            if not customers:
                return {"updated": 0, "at_risk_transitions": 0}

            active_rows = []
            inactive_customers = []
            for c in customers:
                orders_cnt = int(c.total_orders or 0)
                spent = float(c.total_spending or 0)
                if orders_cnt > 0 and c.last_purchase_date:
                    recency_days = max(0, (now - c.last_purchase_date).days)
                    active_rows.append({
                        "customer_id": c.id,
                        "name": c.name,
                        "recency": recency_days,
                        "frequency": orders_cnt,
                        "monetary": spent,
                    })
                else:
                    inactive_customers.append(c)

            existing_segments = {
                s.customer_id: s
                for s in db.query(CustomerSegment).filter(CustomerSegment.workspace_id == ws_id).all()
            }

            updated_count = 0
            at_risk_vips = []

            if len(active_rows) >= 5:
                df = pd.DataFrame(active_rows)
                df["r_score"] = pd.qcut(df["recency"].rank(method="first", ascending=False), 5, labels=[1, 2, 3, 4, 5]).astype(int)
                df["f_score"] = pd.qcut(df["frequency"].rank(method="first", ascending=True), 5, labels=[1, 2, 3, 4, 5]).astype(int)
                df["m_score"] = pd.qcut(df["monetary"].rank(method="first", ascending=True), 5, labels=[1, 2, 3, 4, 5]).astype(int)

                for row in df.itertuples(index=False):
                    seg_name, is_vip = cls.classify_segment(row.r_score, row.f_score, row.m_score, has_orders=True)
                    prev_seg = existing_segments.get(row.customer_id)
                    prev_name = prev_seg.segment_name if prev_seg else None

                    if prev_seg:
                        prev_seg.r_score = int(row.r_score)
                        prev_seg.f_score = int(row.f_score)
                        prev_seg.m_score = int(row.m_score)
                        prev_seg.segment_name = seg_name
                        prev_seg.is_vip = bool(is_vip)
                        prev_seg.calculated_at = now
                    else:
                        db.add(CustomerSegment(
                            workspace_id=ws_id,
                            customer_id=int(row.customer_id),
                            r_score=int(row.r_score),
                            f_score=int(row.f_score),
                            m_score=int(row.m_score),
                            segment_name=seg_name,
                            is_vip=bool(is_vip),
                            calculated_at=now,
                        ))

                    if seg_name == "At Risk" and prev_name in ("Champions", "Loyal"):
                        at_risk_vips.append(row.name)
                    updated_count += 1
            else:
                for r_item in active_rows:
                    rec_d = r_item["recency"]
                    freq = r_item["frequency"]
                    mon = r_item["monetary"]
                    r_sc = 5 if rec_d <= 14 else (4 if rec_d <= 45 else (3 if rec_d <= 90 else (2 if rec_d <= 180 else 1)))
                    f_sc = 5 if freq >= 10 else (4 if freq >= 5 else (3 if freq >= 3 else (2 if freq >= 2 else 1)))
                    m_sc = 5 if mon >= 20_000_000 else (4 if mon >= 10_000_000 else (3 if mon >= 3_000_000 else (2 if mon >= 1_000_000 else 1)))
                    seg_name, is_vip = cls.classify_segment(r_sc, f_sc, m_sc, has_orders=True)
                    prev_seg = existing_segments.get(r_item["customer_id"])
                    if prev_seg:
                        prev_seg.r_score, prev_seg.f_score, prev_seg.m_score = r_sc, f_sc, m_sc
                        prev_seg.segment_name, prev_seg.is_vip, prev_seg.calculated_at = seg_name, is_vip, now
                    else:
                        db.add(CustomerSegment(
                            workspace_id=ws_id,
                            customer_id=r_item["customer_id"],
                            r_score=r_sc, f_score=f_sc, m_score=m_sc,
                            segment_name=seg_name, is_vip=is_vip, calculated_at=now
                        ))
                    updated_count += 1

            for c in inactive_customers:
                age_days = max(0, (now - c.created_at).days) if c.created_at else 0
                seg_name, is_vip = cls.classify_segment(5 if age_days <= 30 else 1, 1, 1, has_orders=False, days_since_created=age_days)
                r_val = 5 if age_days <= 30 else 1
                prev_seg = existing_segments.get(c.id)
                if prev_seg:
                    prev_seg.r_score, prev_seg.f_score, prev_seg.m_score = r_val, 1, 1
                    prev_seg.segment_name, prev_seg.is_vip, prev_seg.calculated_at = seg_name, is_vip, now
                else:
                    db.add(CustomerSegment(
                        workspace_id=ws_id,
                        customer_id=c.id,
                        r_score=r_val, f_score=1, m_score=1,
                        segment_name=seg_name, is_vip=is_vip, calculated_at=now
                    ))
                updated_count += 1

            if at_risk_vips:
                sample_names = ", ".join(at_risk_vips[:3])
                db.add(Notification(
                    workspace_id=ws_id,
                    type="customer",
                    severity="danger",
                    title=f"{len(at_risk_vips)} loyal customer(s) transitioned to At Risk",
                    message=f"Customers ({sample_names}) show declining purchase activity. Review retention actions.",
                    target_page="customers-analytics",
                    created_at=now,
                ))

            db.commit()
            return {"updated": updated_count, "at_risk_transitions": len(at_risk_vips)}

    @classmethod
    def recompute_for_customer(cls, db: Session, customer_id: int, workspace_id: Optional[int] = None) -> Optional[CustomerSegment]:
        ws_id = int(workspace_id) if workspace_id is not None else require_workspace_id()
        with tenant_context(ws_id):
            total_customers = db.query(Customer.id).filter(Customer.workspace_id == ws_id).count()
            if total_customers <= 5000:
                cls.recompute_all(db, workspace_id=ws_id)
                return (
                    db.query(CustomerSegment)
                    .filter(CustomerSegment.workspace_id == ws_id, CustomerSegment.customer_id == customer_id)
                    .first()
                )

            now = datetime.utcnow()
            c = db.query(Customer).filter(Customer.workspace_id == ws_id, Customer.id == customer_id).first()
            if not c:
                return None
            orders_cnt = int(c.total_orders or 0)
            spent = float(c.total_spending or 0)
            if orders_cnt == 0 or not c.last_purchase_date:
                age_days = max(0, (now - c.created_at).days) if c.created_at else 0
                seg_name, is_vip = cls.classify_segment(5 if age_days <= 30 else 1, 1, 1, False, age_days)
                r_sc, f_sc, m_sc = (5 if age_days <= 30 else 1), 1, 1
            else:
                rec_d = max(0, (now - c.last_purchase_date).days)
                r_sc = 5 if rec_d <= 14 else (4 if rec_d <= 45 else (3 if rec_d <= 90 else (2 if rec_d <= 180 else 1)))
                f_sc = 5 if orders_cnt >= 12 else (4 if orders_cnt >= 6 else (3 if orders_cnt >= 3 else (2 if orders_cnt >= 2 else 1)))
                m_sc = 5 if spent >= 40_000_000 else (4 if spent >= 15_000_000 else (3 if spent >= 5_000_000 else 2))
                seg_name, is_vip = cls.classify_segment(r_sc, f_sc, m_sc, True)

            seg = (
                db.query(CustomerSegment)
                .filter(CustomerSegment.workspace_id == ws_id, CustomerSegment.customer_id == c.id)
                .first()
            )
            if seg:
                seg.r_score, seg.f_score, seg.m_score = r_sc, f_sc, m_sc
                seg.segment_name, seg.is_vip, seg.calculated_at = seg_name, is_vip, now
            else:
                seg = CustomerSegment(
                    workspace_id=ws_id,
                    customer_id=c.id, r_score=r_sc, f_score=f_sc, m_score=m_sc,
                    segment_name=seg_name, is_vip=is_vip, calculated_at=now
                )
                db.add(seg)
            db.commit()
            return seg
