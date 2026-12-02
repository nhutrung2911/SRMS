import os
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import httpx
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from app.models import (
    Order, OrderDetail, Product, Customer, CustomerSegment,
    Promotion, Recommendation, SystemSetting, User
)

def _vnd(v: float) -> str:
    return f"{int(round(v)):,}₫".replace(",", ".")

class CopilotService:
    """
    AI Business Copilot for SRMS:
    - Extracts live verified operational telemetry from MySQL.
    - Uses Google Gemini API if configured in .env or Workspace Settings.
    - Falls back seamlessly to a fast, deterministic Vietnamese Business Analytics Engine (0 cost, works offline).
    """

    @staticmethod
    def _get_gemini_key(db: Session) -> Optional[str]:
        row = db.query(SystemSetting).filter(SystemSetting.key == "workspace").first()
        if row and isinstance(row.value, dict):
            key = (row.value.get("integrations") or {}).get("geminiApiKey", "").strip()
            if key:
                return key
        env_key = os.getenv("GEMINI_API_KEY", "").strip()
        return env_key or None

    @staticmethod
    def _collect_live_context(db: Session) -> Dict[str, Any]:
        now = datetime.utcnow()
        thirty_days_ago = now - timedelta(days=30)

        # 1. Overall P&L
        ord_stats = db.query(
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_amount), 0),
            func.coalesce(func.sum(Order.discount_amount), 0),
            func.coalesce(func.sum(Order.final_amount), 0),
            func.coalesce(func.sum(Order.platform_fee + Order.shipping_fee_seller + Order.affiliate_fee), 0),
        ).filter(Order.status == "Completed").first()

        total_cogs = float(
            db.query(func.coalesce(func.sum(OrderDetail.cost_price * OrderDetail.quantity), 0))
            .join(Order, OrderDetail.order_id == Order.id)
            .filter(Order.status == "Completed").scalar() or 0
        )

        total_orders = int(ord_stats[0] or 0)
        gross_rev = float(ord_stats[1] or 0)
        total_disc = float(ord_stats[2] or 0)
        net_rev = float(ord_stats[3] or 0)
        total_fees = float(ord_stats[4] or 0)
        true_net_profit = net_rev - total_cogs - total_fees
        net_margin = round((true_net_profit / net_rev) * 100, 1) if net_rev > 0 else 0.0

        # 2. Channels
        ch_rows = db.query(
            func.coalesce(Order.channel, "POS"),
            func.count(Order.id),
            func.coalesce(func.sum(Order.final_amount), 0),
            func.coalesce(func.sum(Order.platform_fee + Order.shipping_fee_seller + Order.affiliate_fee), 0),
        ).filter(Order.status == "Completed").group_by(func.coalesce(Order.channel, "POS")).all()
        channels = [
            {"channel": r[0], "orders": int(r[1]), "revenue": float(r[2]), "fees": float(r[3])}
            for r in ch_rows
        ]

        # 3. Loss-making orders
        loss_orders = db.query(Order).filter(
            Order.status == "Completed", Order.net_profit.isnot(None), Order.net_profit < 0
        ).order_by(Order.net_profit.asc()).limit(5).all()

        # 4. Top selling & Low-stock products
        top_prods = db.query(
            Product.name, Product.sku, func.sum(OrderDetail.total).label("rev"), func.sum(OrderDetail.profit).label("prof")
        ).join(OrderDetail, OrderDetail.product_id == Product.id)\
         .join(Order, OrderDetail.order_id == Order.id)\
         .filter(Order.status == "Completed")\
         .group_by(Product.id, Product.name, Product.sku)\
         .order_by(desc("rev")).limit(5).all()

        low_stock = db.query(Product).filter(
            Product.status == "Active", Product.stock_quantity <= Product.reorder_level
        ).order_by(Product.stock_quantity.asc()).limit(5).all()

        # Slow moving with high stock
        sold_30_map = dict(
            db.query(OrderDetail.product_id, func.sum(OrderDetail.quantity))
            .join(Order, OrderDetail.order_id == Order.id)
            .filter(Order.status == "Completed", Order.order_date >= thirty_days_ago)
            .group_by(OrderDetail.product_id).all()
        )
        dead_stock = sorted(
            [p for p in db.query(Product).filter(Product.stock_quantity >= 150).all() if float(sold_30_map.get(p.id, 0)) <= 6],
            key=lambda x: x.stock_quantity,
            reverse=True
        )[:5]

        # 5. Customer RFM
        seg_counts = dict(
            db.query(CustomerSegment.segment_name, func.count(CustomerSegment.id))
            .group_by(CustomerSegment.segment_name).all()
        )
        vip_count = db.query(func.count(CustomerSegment.id)).filter(CustomerSegment.is_vip == True).scalar() or 0
        total_customers = db.query(func.count(Customer.id)).scalar() or 0

        # 6. Pending AI Recommendations & Active Promotions
        pending_recs = db.query(Recommendation).filter(Recommendation.status == "Pending").limit(5).all()
        active_promos = db.query(Promotion).filter(Promotion.status == "Active").limit(5).all()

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
            "loss_orders": [{"id": o.id, "code": o.external_order_code, "channel": o.channel, "net_profit": float(o.net_profit)} for o in loss_orders],
            "top_products": [{"name": r[0], "sku": r[1], "revenue": float(r[2]), "profit": float(r[3])} for r in top_prods],
            "low_stock": [{"name": p.name, "sku": p.sku, "stock": p.stock_quantity, "reorder": p.reorder_level} for p in low_stock],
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
        actions = []

        if any(k in q for k in ["lỗ", "lo ", "phí sàn", "phi san", "shopee", "tiktok", "kênh", "kenh", "waterfall"]):
            lines = [
                f"**Phân tích Lợi nhuận Ròng & Phí Sàn (dữ liệu thực):**",
                f"- Tổng doanh thu thuần: **{_vnd(ctx['net_rev'])}** ({ctx['total_orders']:,} đơn hoàn tất)",
                f"- Giá vốn (COGS): **-{_vnd(ctx['total_cogs'])}** | Phí sàn & Ship/Affiliate: **-{_vnd(ctx['total_fees'])}**",
                f"- **Lợi nhuận ròng thực bỏ túi: {_vnd(ctx['true_net_profit'])}** (Biên ròng: **{ctx['net_margin']}%**)",
            ]
            if ctx["channels"]:
                lines.append("\n**Hiệu quả theo từng kênh bán:**")
                for ch in ctx["channels"]:
                    fee_pct = round((ch["fees"] / ch["revenue"]) * 100, 1) if ch["revenue"] > 0 else 0
                    lines.append(f"- **{ch['channel']}**: {ch['orders']} đơn · DT {_vnd(ch['revenue'])} · Phí {_vnd(ch['fees'])} ({fee_pct}%)")
            if ctx["loss_orders"]:
                lines.append(f"\n⚠️ **Cảnh báo:** Phát hiện **{len(ctx['loss_orders'])} đơn hàng bị LỖ NGẦM** (nặng nhất: đơn #{ctx['loss_orders'][0]['id']} lỗ {_vnd(abs(ctx['loss_orders'][0]['net_profit']))}).")
            else:
                lines.append("\n✅ Hiện chưa ghi nhận đơn hàng nào có lợi nhuận ròng âm. Bạn có thể bấm *Import Excel* ở trang Orders để kiểm tra file Shopee/TikTok mới nhất.")
            actions = [
                {"label": "Mở Revenue Analytics (Waterfall)", "page": "revenue-analytics"},
                {"label": "Import Excel Shopee/TikTok", "page": "orders"},
            ]
            return {"reply": "\n".join(lines), "suggested_actions": actions}

        if any(k in q for k in ["tồn kho", "ton kho", "hết hàng", "het hang", "chậm", "cham", "dead", "kho", "nhập hàng"]):
            lines = ["**Báo cáo Sức khỏe Tồn kho hiện tại:**"]
            if ctx["low_stock"]:
                lines.append(f"\n🔴 **Sắp hết hàng / Dưới mức an toàn ({len(ctx['low_stock'])} SKU):**")
                for p in ctx["low_stock"]:
                    lines.append(f"- **{p['name']}** (`{p['sku']}`): còn **{p['stock']}** sp (ngưỡng nhập: {p['reorder']})")
            else:
                lines.append("\n✅ Hiện không có sản phẩm nào chạm đáy tồn kho.")
            if ctx["dead_stock"]:
                lines.append(f"\n🟠 **Hàng tồn đọng chậm luân chuyển ({len(ctx['dead_stock'])} SKU):**")
                for p in ctx["dead_stock"][:3]:
                    lines.append(f"- **{p['name']}** (`{p['sku']}`): tồn **{p['stock']}** sp — nên chạy xả hàng 10–15% để thu hồi vốn.")
            actions = [
                {"label": "Mở trang Inventory", "page": "inventory"},
                {"label": "Duyệt đề xuất AI", "page": "ai-recommendations"},
            ]
            return {"reply": "\n".join(lines), "suggested_actions": actions}

        if any(k in q for k in ["khách", "khach", "vip", "rfm", "at risk", "rời bỏ", "roi bo", "customer"]):
            segs = ctx["seg_counts"]
            lines = [
                f"**Phân tích Tệp Khách hàng RFM ({ctx['total_customers']} khách hàng):**",
                f"- Khách hàng **VIP**: **{ctx['vip_count']}** người",
                f"- **Champions**: {segs.get('Champions', 0)} · **Loyal**: {segs.get('Loyal', 0)} · **Recent**: {segs.get('Recent', 0)}",
                f"- ⚠️ **At Risk (Nguy cơ rời bỏ)**: **{segs.get('At Risk', 0)}** · **Lost**: **{segs.get('Lost', 0)}**",
                "\n💡 *Gợi ý hành động:* Tập trung gửi voucher 10–15% cho nhóm **At Risk** có chi tiêu cao để kéo tỷ lệ quay lại.",
            ]
            actions = [
                {"label": "Xem Customer Analytics", "page": "customers-analytics"},
                {"label": "Tạo chiến dịch Win-Back", "page": "promotions"},
            ]
            return {"reply": "\n".join(lines), "suggested_actions": actions}

        if any(k in q for k in ["bán chạy", "ban chay", "top", "sản phẩm", "san pham", "sku", "product"]):
            lines = ["**Top Sản phẩm mang lại Doanh thu cao nhất:**"]
            for i, p in enumerate(ctx["top_products"], 1):
                lines.append(f"{i}. **{p['name']}** (`{p['sku']}`): Doanh thu **{_vnd(p['revenue'])}** · Lãi gộp **{_vnd(p['profit'])}**")
            actions = [
                {"label": "Xem Product Analytics", "page": "products-analytics"},
                {"label": "Quản lý Sản phẩm", "page": "products"},
            ]
            return {"reply": "\n".join(lines), "suggested_actions": actions}

        if any(k in q for k in ["đề xuất", "de xuat", "khuyến mãi", "khuyen mai", "promo", "ai", "gợi ý", "goi y"]):
            lines = [f"**Tổng hợp Đề xuất AI & Khuyến mãi:**"]
            lines.append(f"- Đang có **{len(ctx['pending_recs'])} đề xuất AI** chờ duyệt thực thi 1-click:")
            for r in ctx["pending_recs"][:3]:
                lines.append(f"  • [{r['type']}] {r['action']}")
            lines.append(f"- Chiến dịch khuyến mãi đang chạy: **{len(ctx['active_promos'])}** chiến dịch.")
            actions = [
                {"label": "Duyệt AI Recommendations", "page": "ai-recommendations"},
                {"label": "Quản lý Promotions", "page": "promotions"},
            ]
            return {"reply": "\n".join(lines), "suggested_actions": actions}

        # Default Executive Overview
        lines = [
            f"**Tóm tắt Sức khỏe Kinh doanh SRMS (Thời gian thực):**",
            f"- Tổng đơn hoàn tất: **{ctx['total_orders']:,}** · Doanh thu thuần: **{_vnd(ctx['net_rev'])}**",
            f"- Lợi nhuận ròng thực (sau COGS & Phí sàn): **{_vnd(ctx['true_net_profit'])}** (Biên ròng **{ctx['net_margin']}%**)",
            f"- Tệp khách hàng: **{ctx['total_customers']}** khách (**{ctx['vip_count']} VIP**, **{ctx['seg_counts'].get('At Risk', 0)} At-Risk**)",
            f"- Đề xuất AI đang chờ duyệt: **{len(ctx['pending_recs'])}** hành động tối ưu.",
            "\nBạn có thể hỏi sâu hơn về: *\"Phí sàn & đơn lỗ ngầm\"*, *\"Hàng sắp hết / tồn đọng\"*, *\"Top sản phẩm bán chạy\"*, hoặc *\"Khách hàng VIP sắp rời bỏ\"*!",
        ]
        return {
            "reply": "\n".join(lines),
            "suggested_actions": [
                {"label": "Xem Revenue Analytics", "page": "revenue-analytics"},
                {"label": "Duyệt AI Recommendations", "page": "ai-recommendations"},
            ],
        }

    @classmethod
    def chat(cls, db: Session, question: str) -> Dict[str, Any]:
        ctx = cls._collect_live_context(db)
        gemini_key = cls._get_gemini_key(db)

        if gemini_key:
            try:
                system_prompt = (
                    "Bạn là SRMS AI Business Copilot — chuyên gia tài chính bán lẻ và TMĐT (Shopee, TikTok Shop, KiotViet) cho chủ cửa hàng Việt Nam. "
                    "Trả lời ngắn gọn, súc tích bằng tiếng Việt (tối đa 6-8 dòng gạch đầu dòng), dựa 100% trên dữ liệu thật dưới đây, không bịa đặt số liệu.\n"
                    f"DỮ LIỆU THỰC CỦA CỬA HÀNG:\n{ctx}"
                )
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={gemini_key}"
                payload = {
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\nCâu hỏi của chủ cửa hàng: {question}"}]}],
                    "generationConfig": {"temperature": 0.3, "maxOutputTokens": 600},
                }
                with httpx.Client(timeout=12.0) as client:
                    resp = client.post(url, json=payload)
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
