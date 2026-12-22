from datetime import datetime, timedelta
from typing import Dict, Any, Optional
import httpx
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.models import (
    Order,
    OrderDetail,
    Product,
    Customer,
    CustomerSegment,
    Promotion,
    Recommendation,
    SystemSetting,
)
from app.tenant import tenant_context


def _vnd(v: float) -> str:
    return f"₫{int(round(v)):,}"


class CopilotService:
    """
    Tenant-isolated Revenue Analyst Copilot for SRMS:
    - Extracts live operational telemetry strictly for the given workspace_id.
    - Uses ONLY that workspace's Gemini API key (sent via x-goog-api-key header, never URL query).
    - Falls back cleanly to deterministic SQL ledger analytics when no workspace key is set.
    """

    @staticmethod
    def _get_workspace_gemini_key(db: Session, workspace_id: int) -> Optional[str]:
        row = (
            db.query(SystemSetting)
            .filter(SystemSetting.workspace_id == workspace_id, SystemSetting.key == "workspace")
            .first()
        )
        if row and isinstance(row.value, dict):
            key = (row.value.get("integrations") or {}).get("geminiApiKey", "").strip()
            if key:
                return key
        return None

    @staticmethod
    def _collect_live_context(db: Session, workspace_id: int) -> Dict[str, Any]:
        now = datetime.utcnow()
        thirty_days_ago = now - timedelta(days=30)

        with tenant_context(workspace_id):
            ord_stats = (
                db.query(
                    func.count(Order.id),
                    func.coalesce(func.sum(Order.total_amount), 0),
                    func.coalesce(func.sum(Order.discount_amount), 0),
                    func.coalesce(func.sum(Order.final_amount), 0),
                    func.coalesce(func.sum(Order.platform_fee + Order.shipping_fee_seller + Order.affiliate_fee), 0),
                )
                .filter(Order.workspace_id == workspace_id, Order.status == "Completed")
                .first()
            )

            total_cogs = float(
                db.query(func.coalesce(func.sum(OrderDetail.cost_price * OrderDetail.quantity), 0))
                .join(Order, OrderDetail.order_id == Order.id)
                .filter(Order.workspace_id == workspace_id, Order.status == "Completed")
                .scalar()
                or 0
            )

            total_orders = int(ord_stats[0] or 0)
            gross_rev = float(ord_stats[1] or 0)
            total_disc = float(ord_stats[2] or 0)
            net_rev = float(ord_stats[3] or 0)
            total_fees = float(ord_stats[4] or 0)
            true_net_profit = net_rev - total_cogs - total_fees
            net_margin = round((true_net_profit / net_rev) * 100, 1) if net_rev > 0 else 0.0

            ch_rows = (
                db.query(
                    func.coalesce(Order.channel, "POS"),
                    func.count(Order.id),
                    func.coalesce(func.sum(Order.final_amount), 0),
                    func.coalesce(func.sum(Order.platform_fee + Order.shipping_fee_seller + Order.affiliate_fee), 0),
                )
                .filter(Order.workspace_id == workspace_id, Order.status == "Completed")
                .group_by(func.coalesce(Order.channel, "POS"))
                .all()
            )
            channels = [
                {"channel": r[0], "orders": int(r[1]), "revenue": float(r[2]), "fees": float(r[3])}
                for r in ch_rows
            ]

            loss_orders = (
                db.query(Order)
                .filter(
                    Order.workspace_id == workspace_id,
                    Order.status == "Completed",
                    Order.net_profit.isnot(None),
                    Order.net_profit < 0,
                )
                .order_by(Order.net_profit.asc())
                .limit(5)
                .all()
            )

            top_prods = (
                db.query(
                    Product.name,
                    Product.sku,
                    func.sum(OrderDetail.total).label("rev"),
                    func.sum(OrderDetail.profit).label("prof"),
                )
                .join(OrderDetail, OrderDetail.product_id == Product.id)
                .join(Order, OrderDetail.order_id == Order.id)
                .filter(
                    Product.workspace_id == workspace_id,
                    Order.workspace_id == workspace_id,
                    Order.status == "Completed",
                )
                .group_by(Product.id, Product.name, Product.sku)
                .order_by(desc("rev"))
                .limit(5)
                .all()
            )

            low_stock = (
                db.query(Product)
                .filter(
                    Product.workspace_id == workspace_id,
                    Product.status == "Active",
                    Product.stock_quantity <= Product.reorder_level,
                )
                .order_by(Product.stock_quantity.asc())
                .limit(5)
                .all()
            )

            sold_30_map = dict(
                db.query(OrderDetail.product_id, func.sum(OrderDetail.quantity))
                .join(Order, OrderDetail.order_id == Order.id)
                .filter(
                    Order.workspace_id == workspace_id,
                    Order.status == "Completed",
                    Order.order_date >= thirty_days_ago,
                )
                .group_by(OrderDetail.product_id)
                .all()
            )
            dead_stock = sorted(
                [
                    p
                    for p in db.query(Product)
                    .filter(Product.workspace_id == workspace_id, Product.stock_quantity >= 150)
                    .all()
                    if float(sold_30_map.get(p.id, 0)) <= 6
                ],
                key=lambda x: x.stock_quantity,
                reverse=True,
            )[:5]

            seg_counts = dict(
                db.query(CustomerSegment.segment_name, func.count(CustomerSegment.id))
                .filter(CustomerSegment.workspace_id == workspace_id)
                .group_by(CustomerSegment.segment_name)
                .all()
            )
            vip_count = (
                db.query(func.count(CustomerSegment.id))
                .filter(CustomerSegment.workspace_id == workspace_id, CustomerSegment.is_vip == True)
                .scalar()
                or 0
            )
            total_customers = (
                db.query(func.count(Customer.id)).filter(Customer.workspace_id == workspace_id).scalar() or 0
            )

            pending_recs = (
                db.query(Recommendation)
                .filter(Recommendation.workspace_id == workspace_id, Recommendation.status == "Pending")
                .limit(5)
                .all()
            )
            active_promos = (
                db.query(Promotion)
                .filter(Promotion.workspace_id == workspace_id, Promotion.status == "Active")
                .limit(5)
                .all()
            )

        return {
            "total_orders": total_orders,
            "gross_rev": gross_rev,
            "total_disc": total_disc,
            "net_rev": net_rev,
            "total_cogs": total_cogs,
            "total_fees": total_fees,
            "true_net_profit": true_net_profit,
            "net_margin": net_margin,
            "channels": channels,
            "loss_orders": [
                {"id": o.id, "code": o.external_order_code, "channel": o.channel, "net_profit": float(o.net_profit)}
                for o in loss_orders
            ],
            "top_products": [{"name": r[0], "sku": r[1], "revenue": float(r[2]), "profit": float(r[3])} for r in top_prods],
            "low_stock": [
                {"name": p.name, "sku": p.sku, "stock": p.stock_quantity, "reorder": p.reorder_level} for p in low_stock
            ],
            "dead_stock": [{"name": p.name, "sku": p.sku, "stock": p.stock_quantity} for p in dead_stock],
            "seg_counts": seg_counts,
            "vip_count": int(vip_count),
            "total_customers": int(total_customers),
            "pending_recs": [{"id": r.id, "type": r.type, "action": r.recommended_action} for r in pending_recs],
            "active_promos": [{"name": pr.name, "val": float(pr.discount_value), "type": pr.discount_type} for pr in active_promos],
        }

    @classmethod
    def _smart_analytics_reply(cls, question: str, ctx: Dict[str, Any]) -> Dict[str, Any]:
        q = question.lower()

        if any(k in q for k in ["fee", "loss", "bleed", "margin", "shopee", "tiktok", "channel", "waterfall", "lỗ", "phí sàn"]):
            lines = [
                "**Net Margin & Marketplace Fee Reconciliation:**",
                f"- Net Revenue: **{_vnd(ctx['net_rev'])}** ({ctx['total_orders']:,} completed orders)",
                f"- COGS: **-{_vnd(ctx['total_cogs'])}** · Platform, Shipping & Affiliate Fees: **-{_vnd(ctx['total_fees'])}**",
                f"- **True Net Profit: {_vnd(ctx['true_net_profit'])}** (Net Margin: **{ctx['net_margin']}%**)",
            ]
            if ctx["channels"]:
                lines.append("\n**Channel Breakdown:**")
                for ch in ctx["channels"]:
                    fee_pct = round((ch["fees"] / ch["revenue"]) * 100, 1) if ch["revenue"] > 0 else 0
                    lines.append(
                        f"- **{ch['channel']}**: {ch['orders']} orders · Rev {_vnd(ch['revenue'])} · Fees {_vnd(ch['fees'])} ({fee_pct}%)"
                    )
            if ctx["loss_orders"]:
                lines.append(
                    f"\n**Margin Alert:** Detected **{len(ctx['loss_orders'])} negative-margin order(s)** (worst: Order #{ctx['loss_orders'][0]['id']} at -{_vnd(abs(ctx['loss_orders'][0]['net_profit']))})."
                )
            else:
                lines.append("\nNo negative-margin orders detected in the completed ledger.")
            return {
                "reply": "\n".join(lines),
                "suggested_actions": [
                    {"label": "Open Revenue & Margin", "page": "revenue-analytics"},
                    {"label": "Import Marketplace Orders", "page": "orders"},
                ],
            }

        if any(k in q for k in ["stock", "inventory", "slow", "dead", "restock", "warehouse", "tồn kho", "hết hàng"]):
            lines = ["**Warehouse & Inventory Velocity Summary:**"]
            if ctx["low_stock"]:
                lines.append(f"\n**Below Reorder Threshold ({len(ctx['low_stock'])} SKUs):**")
                for p in ctx["low_stock"]:
                    lines.append(f"- **{p['name']}** (`{p['sku']}`): **{p['stock']}** units left (reorder at {p['reorder']})")
            else:
                lines.append("\nAll active SKUs are currently above their reorder threshold.")
            if ctx["dead_stock"]:
                lines.append(f"\n**Slow-Moving Excess Stock ({len(ctx['dead_stock'])} SKUs):**")
                for p in ctx["dead_stock"][:3]:
                    lines.append(
                        f"- **{p['name']}** (`{p['sku']}`): **{p['stock']}** units on hand — consider a targeted 10–15% clearance campaign."
                    )
            return {
                "reply": "\n".join(lines),
                "suggested_actions": [
                    {"label": "Open Inventory", "page": "inventory"},
                    {"label": "Review Recommendations", "page": "ai-recommendations"},
                ],
            }

        if any(k in q for k in ["vip", "rfm", "risk", "cohort", "customer", "churn", "khách"]):
            segs = ctx["seg_counts"]
            lines = [
                f"**RFM Customer Cohort Distribution ({ctx['total_customers']} customers):**",
                f"- **VIP Accounts**: **{ctx['vip_count']}**",
                f"- **Champions**: {segs.get('Champions', 0)} · **Loyal**: {segs.get('Loyal', 0)} · **Recent**: {segs.get('Recent', 0)}",
                f"- **At Risk**: **{segs.get('At Risk', 0)}** · **Lost**: **{segs.get('Lost', 0)}**",
                "\nRecommended action: launch a targeted retention voucher for **At Risk** high-spend buyers before they lapse.",
            ]
            return {
                "reply": "\n".join(lines),
                "suggested_actions": [
                    {"label": "Open Customers (RFM)", "page": "customers-analytics"},
                    {"label": "Launch Retention Campaign", "page": "promotions"},
                ],
            }

        if any(k in q for k in ["top", "sku", "product", "best", "bán chạy", "sản phẩm"]):
            lines = ["**Top Performing SKUs:**"]
            for i, p in enumerate(ctx["top_products"], 1):
                lines.append(
                    f"{i}. **{p['name']}** (`{p['sku']}`): Revenue **{_vnd(p['revenue'])}** · Gross Profit **{_vnd(p['profit'])}**"
                )
            return {
                "reply": "\n".join(lines),
                "suggested_actions": [
                    {"label": "Open SKU Performance", "page": "products-analytics"},
                    {"label": "Manage Catalog", "page": "products"},
                ],
            }

        lines = [
            "**Workspace Executive Snapshot:**",
            f"- Completed Orders: **{ctx['total_orders']:,}** · Net Revenue: **{_vnd(ctx['net_rev'])}**",
            f"- True Net Profit (after COGS & Marketplace Fees): **{_vnd(ctx['true_net_profit'])}** (**{ctx['net_margin']}%** net margin)",
            f"- Customer Base: **{ctx['total_customers']}** (**{ctx['vip_count']} VIP**, **{ctx['seg_counts'].get('At Risk', 0)} At-Risk**)",
            f"- Open Recommendations: **{len(ctx['pending_recs'])}** action(s) awaiting review.",
        ]
        return {
            "reply": "\n".join(lines),
            "suggested_actions": [
                {"label": "Open Revenue & Margin", "page": "revenue-analytics"},
                {"label": "Review Recommendations", "page": "ai-recommendations"},
            ],
        }

    @classmethod
    def chat(cls, db: Session, question: str, workspace_id: int, language: str = "en") -> Dict[str, Any]:
        ctx = cls._collect_live_context(db, workspace_id=workspace_id)
        with tenant_context(workspace_id):
            gemini_key = cls._get_workspace_gemini_key(db, workspace_id=workspace_id)

        lang_names = {
            "en": "English",
            "vi": "Vietnamese (Tiếng Việt)",
            "zh": "Simplified Chinese (简体中文)",
            "ja": "Japanese (日本語)",
            "ko": "Korean (한국어)",
            "th": "Thai (ภาษาไทย)",
            "id": "Indonesian (Bahasa Indonesia)",
            "fr": "French (Français)",
            "es": "Spanish (Español)",
            "de": "German (Deutsch)",
        }
        target_lang = lang_names.get((language or "en").lower(), "English")

        if gemini_key:
            try:
                system_prompt = (
                    f"You are the SRMS Revenue Analyst — an e-commerce and retail financial advisor (Shopee, TikTok Shop, POS). "
                    f"Respond concisely in {target_lang} (at most 6-8 bullet lines) strictly grounded in the live workspace data below. Never invent numbers.\n"
                    f"LIVE WORKSPACE LEDGER:\n{ctx}"
                )
                url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent"
                headers = {"x-goog-api-key": gemini_key, "Content-Type": "application/json"}
                payload = {
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\nMerchant question: {question}"}]}],
                    "generationConfig": {"temperature": 0.3, "maxOutputTokens": 600},
                }
                with httpx.Client(timeout=12.0) as client:
                    resp = client.post(url, headers=headers, json=payload)
                    if resp.status_code == 200:
                        data = resp.json()
                        text_out = data["candidates"][0]["content"]["parts"][0]["text"]
                        fallback = cls._smart_analytics_reply(question, ctx)
                        return {
                            "reply": text_out,
                            "mode": "gemini",
                            "suggested_actions": fallback["suggested_actions"],
                        }
            except Exception:
                pass

        res = cls._smart_analytics_reply(question, ctx)
        res["mode"] = "smart-analytics"
        return res
