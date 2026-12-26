import io
import re
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional, Tuple
import pandas as pd
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.models import (
    Order, OrderDetail, Payment, Product, Customer, Category,
    InventoryTransaction, RevenueDaily, ImportBatch, SystemSetting, Notification, User
)
from app.services.rfm_service import RfmService
from app.services.recommendation_engine import RecommendationEngine
from app.tenant import require_workspace_id, tenant_context

CHANNEL_DISPLAY = {
    "shopee": "Shopee",
    "tiktok": "TikTok Shop",
    "kiotviet": "KiotViet",
    "standard": "Website / D2C",
}

# Column aliases (lowercase stripped) for automatic mapping across Vietnamese & English exports
FIELD_ALIASES: Dict[str, List[str]] = {
    "order_code": [
        "order_code", "external_order_code", "mã đơn hàng", "ma don hang",
        "order id", "mã hóa đơn", "ma hoa don", "order_id", "invoice_code"
    ],
    "order_date": [
        "order_date", "ngày đặt hàng", "ngay dat hang", "created time",
        "thời gian", "thoi gian", "ngày tạo", "order time", "date"
    ],
    "channel": ["channel", "kênh bán", "kenh ban", "nguồn đơn", "source"],
    "customer_name": [
        "customer_name", "người mua", "tên người mua", "buyer username",
        "khách hàng", "khach hang", "tên khách hàng", "customer"
    ],
    "customer_phone": [
        "customer_phone", "số điện thoại", "so dien thoai", "điện thoại",
        "dien thoai", "phone #", "phone", "sđt"
    ],
    "sku": [
        "sku", "mã sku", "sku phân loại hàng", "sku sản phẩm",
        "seller sku", "mã hàng", "ma hang", "product_sku"
    ],
    "product_name": [
        "product_name", "tên sản phẩm", "ten san pham", "product name",
        "tên hàng", "ten hang", "sản phẩm"
    ],
    "quantity": ["quantity", "số lượng", "so luong", "qty"],
    "unit_price": [
        "unit_price", "giá gốc", "giá bán", "đơn giá", "don gia",
        "sku unit original price", "price"
    ],
    "cost_price": ["cost_price", "giá vốn", "gia von", "cogs", "unit_cost"],
    "discount_amount": [
        "discount_amount", "mã giảm giá của shop", "giảm giá", "giam gia",
        "voucher của shop", "sku seller discount", "seller discount", "discount"
    ],
    "platform_fee": [
        "platform_fee", "phí cố định", "phí sàn", "phi san",
        "platform commission fee", "commission fee", "tổng phí sàn"
    ],
    "service_fee": ["phí dịch vụ", "phi dich vu", "phí thanh toán", "phi thanh toan", "service_fee"],
    "shipping_fee_seller": [
        "shipping_fee_seller", "phí vận chuyển người bán chịu", "phí ship shop chịu",
        "shipping fee", "seller shipping fee", "phí vận chuyển"
    ],
    "affiliate_fee": [
        "affiliate_fee", "hoa hồng tiếp thị liên kết", "affiliate commission",
        "phí tiếp thị liên kết", "phí ads", "ads_fee"
    ],
    "status": ["status", "trạng thái đơn hàng", "trạng thái", "trang thai", "order status"],
}

def _to_float(val: Any) -> float:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "-", "n/a"):
        return 0.0
    # Strip currency symbols & thousands separators safely
    s = re.sub(r"[₫đVNDvnd\s]", "", s)
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if len(parts[-1]) == 3:
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    try:
        return abs(float(s))
    except ValueError:
        return 0.0

def _to_int(val: Any, default: int = 1) -> int:
    f = _to_float(val)
    return max(1, int(round(f))) if f > 0 else default

def _parse_date(val: Any) -> datetime:
    if val is None or (not isinstance(val, str) and pd.isna(val)):
        return datetime.utcnow()
    if isinstance(val, pd.Timestamp):
        if pd.isna(val):
            return datetime.utcnow()
        return val.to_pydatetime().replace(tzinfo=None)
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    s = str(val or "").strip()
    if not s or s.lower() in ("nan", "nat", "none"):
        return datetime.utcnow()
    for fmt in (
        "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
        "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
        "%d-%m-%Y %H:%M", "%d-%m-%Y", "%m/%d/%Y %H:%M:%S",
    ):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    try:
        ts = pd.to_datetime(s)
        if pd.isna(ts):
            return datetime.utcnow()
        return ts.to_pydatetime().replace(tzinfo=None)
    except Exception:
        return datetime.utcnow()

def _normalize_status(raw: Any) -> str:
    s = str(raw or "").strip().lower()
    if any(k in s for k in ["hoàn thành", "hoan thanh", "đã giao", "da giao", "completed", "delivered", "thành công"]):
        return "Completed"
    if any(k in s for k in ["hủy", "huy", "cancel"]):
        return "Cancelled"
    if any(k in s for k in ["hoàn tiền", "hoàn trả", "trả hàng", "tra hang", "refund", "return"]):
        return "Refunded"
    if any(k in s for k in ["đang giao", "chờ lấy", "processing", "shipped", "to ship"]):
        return "Processing"
    if any(k in s for k in ["chờ xác nhận", "pending", "unpaid"]):
        return "Pending"
    return "Completed"

class OmnichannelImportService:
    """Parses Shopee, TikTok Shop, KiotViet, and SRMS Standard Excel/CSV files with True Net Profit analysis."""

    @staticmethod
    def _get_default_fee_percent(db: Session, channel_display: str, workspace_id: int) -> float:
        row = (
            db.query(SystemSetting)
            .filter(SystemSetting.workspace_id == workspace_id, SystemSetting.key == "workspace")
            .first()
        )
        if row and isinstance(row.value, dict):
            channels = row.value.get("channels", {})
            cfg = channels.get(channel_display)
            if isinstance(cfg, dict) and "defaultFeePercent" in cfg:
                return float(cfg["defaultFeePercent"])
        defaults = {"Shopee": 14.5, "TikTok Shop": 12.0, "Website / D2C": 2.5, "KiotViet": 0.0}
        return defaults.get(channel_display, 0.0)

    @staticmethod
    def _read_dataframe(file_bytes: bytes, filename: str) -> pd.DataFrame:
        lower = filename.lower()
        if lower.endswith(".xls"):
            raise ValueError("Legacy .xls files are not supported. Please convert the file to .xlsx or .csv.")
        if lower.endswith(".csv"):
            try:
                return pd.read_csv(io.BytesIO(file_bytes), encoding="utf-8-sig")
            except UnicodeDecodeError:
                return pd.read_csv(io.BytesIO(file_bytes), encoding="latin1")
        if not lower.endswith(".xlsx"):
            raise ValueError("Unsupported file format. Only .xlsx and .csv are accepted.")
        return pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl")

    @staticmethod
    def _map_columns(df: pd.DataFrame) -> Dict[str, List[str]]:
        """Maps canonical fields to actual dataframe column names (supporting multiple fee columns)."""
        lower_cols = {str(c).strip().lower(): c for c in df.columns}
        mapping: Dict[str, List[str]] = {}
        for field, aliases in FIELD_ALIASES.items():
            matched = []
            for alias in aliases:
                if alias in lower_cols:
                    matched.append(lower_cols[alias])
            if matched:
                mapping[field] = matched
        return mapping

    @classmethod
    def parse_file(
        cls,
        db: Session,
        file_bytes: bytes,
        filename: str,
        channel_preset: str = "shopee",
        workspace_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        ws_id = int(workspace_id) if workspace_id is not None else require_workspace_id()
        df = cls._read_dataframe(file_bytes, filename)
        df = df.dropna(how="all")
        if df.empty:
            raise ValueError("File does not contain any order rows.")

        col_map = cls._map_columns(df)
        channel_name = CHANNEL_DISPLAY.get(channel_preset.lower(), "Shopee")
        with tenant_context(ws_id):
            default_fee_pct = cls._get_default_fee_percent(db, channel_name, ws_id)

            # Preload catalog SKUs & existing external order codes scoped strictly to workspace
            products_by_sku = {
                p.sku.strip().upper(): p
                for p in db.query(Product).filter(Product.workspace_id == ws_id).all()
                if p.sku
            }
            existing_codes = {
                r[0]
                for r in db.query(Order.external_order_code)
                .filter(Order.workspace_id == ws_id, Order.external_order_code.isnot(None))
                .all()
            }

        grouped_orders: Dict[str, Dict[str, Any]] = {}
        error_rows = 0
        warnings: List[str] = []

        def get_val(row, field: str, default=None):
            cols = col_map.get(field)
            if not cols:
                return default
            val = row.get(cols[0])
            if pd.isna(val):
                return default
            return val

        for idx, row in df.iterrows():
            raw_code = get_val(row, "order_code")
            order_code = str(raw_code).strip() if raw_code is not None and str(raw_code).strip() else f"IMP-{channel_preset.upper()}-{idx + 1}"

            sku_raw = get_val(row, "sku")
            prod_name_raw = get_val(row, "product_name")
            sku = str(sku_raw).strip().upper() if sku_raw else f"EXT-{abs(hash(str(prod_name_raw))) % 100000:05d}"
            prod_name = str(prod_name_raw).strip() if prod_name_raw else f"Imported Item ({sku})"

            qty = _to_int(get_val(row, "quantity", 1), 1)
            unit_price = _to_float(get_val(row, "unit_price", 0))
            if unit_price <= 0:
                error_rows += 1
                continue

            catalog_prod = products_by_sku.get(sku)
            raw_cost = _to_float(get_val(row, "cost_price", 0))
            if raw_cost > 0:
                cost_price = raw_cost
            elif catalog_prod:
                cost_price = float(catalog_prod.cost_price)
            else:
                cost_price = round(unit_price * 0.65)

            discount = _to_float(get_val(row, "discount_amount", 0))
            line_gross = unit_price * qty
            line_net_rev = max(0.0, line_gross - discount)
            line_cogs = cost_price * qty
            line_gross_profit = line_net_rev - line_cogs

            # Sum platform fee + service/payment fee columns if present
            plat_fee = 0.0
            for c_name in col_map.get("platform_fee", []) + col_map.get("service_fee", []):
                plat_fee += _to_float(row.get(c_name, 0))
            ship_fee = _to_float(get_val(row, "shipping_fee_seller", 0))
            aff_fee = _to_float(get_val(row, "affiliate_fee", 0))

            row_channel = str(get_val(row, "channel") or channel_name).strip()
            ord_date = _parse_date(get_val(row, "order_date"))
            ord_status = _normalize_status(get_val(row, "status", "Completed"))
            cust_name = str(get_val(row, "customer_name") or f"{row_channel} Buyer #{order_code[-4:]}").strip()
            cust_phone_raw = get_val(row, "customer_phone")
            cust_phone = str(cust_phone_raw).strip() if cust_phone_raw is not None and str(cust_phone_raw).strip() else None

            if order_code not in grouped_orders:
                grouped_orders[order_code] = {
                    "external_order_code": order_code,
                    "channel": row_channel,
                    "order_date": ord_date,
                    "status": ord_status,
                    "customer_name": cust_name,
                    "customer_phone": cust_phone,
                    "is_duplicate": order_code in existing_codes,
                    "total_amount": 0.0,
                    "discount_amount": 0.0,
                    "final_amount": 0.0,
                    "cogs": 0.0,
                    "gross_profit": 0.0,
                    "platform_fee": 0.0,
                    "shipping_fee_seller": 0.0,
                    "affiliate_fee": 0.0,
                    "net_profit": 0.0,
                    "items": [],
                }

            grp = grouped_orders[order_code]
            grp["total_amount"] += line_gross
            grp["discount_amount"] += discount
            grp["final_amount"] += line_net_rev
            grp["cogs"] += line_cogs
            grp["gross_profit"] += line_gross_profit
            grp["platform_fee"] += plat_fee
            grp["shipping_fee_seller"] += ship_fee
            grp["affiliate_fee"] += aff_fee
            grp["items"].append({
                "sku": sku,
                "product_name": prod_name,
                "matched_product_id": catalog_prod.id if catalog_prod else None,
                "quantity": qty,
                "unit_price": unit_price,
                "cost_price": cost_price,
                "discount_amount": discount,
                "total": line_net_rev,
                "profit": line_gross_profit,
            })

        # Post-pass: apply workspace default fee % if file omitted marketplace fee columns
        parsed_orders = list(grouped_orders.values())
        used_fallback_fee = False
        for o in parsed_orders:
            if o["platform_fee"] == 0 and default_fee_pct > 0 and o["channel"] in ("Shopee", "TikTok Shop"):
                o["platform_fee"] = round(o["final_amount"] * (default_fee_pct / 100.0))
                used_fallback_fee = True
            total_fees = o["platform_fee"] + o["shipping_fee_seller"] + o["affiliate_fee"]
            o["total_fees"] = total_fees
            o["net_profit"] = round(o["gross_profit"] - total_fees)
            o["is_loss"] = o["net_profit"] < 0 and o["status"] == "Completed"

        if used_fallback_fee:
            warnings.append(
                f"Spreadsheet omitted explicit fee columns — applied default {default_fee_pct}% {channel_name} fee rate from Workspace Settings."
            )

        new_orders = [o for o in parsed_orders if not o["is_duplicate"]]
        dup_count = len(parsed_orders) - len(new_orders)
        summary = cls._build_financial_summary(
            channel_name=channel_name,
            filename=filename,
            total_rows=int(len(df)),
            unique_orders=len(parsed_orders),
            active_orders=new_orders,
            skipped_duplicates=dup_count,
            error_rows=error_rows,
            warnings=warnings,
        )

        preview_rows = [
            {
                "order_code": o["external_order_code"],
                "channel": o["channel"],
                "order_date": o["order_date"].strftime("%Y-%m-%d %H:%M"),
                "customer_name": o["customer_name"],
                "items_count": sum(it["quantity"] for it in o["items"]),
                "status": o["status"],
                "final_amount": round(o["final_amount"]),
                "total_fees": round(o["total_fees"]),
                "net_profit": round(o["net_profit"]),
                "is_duplicate": o["is_duplicate"],
                "is_loss": o["is_loss"],
            }
            for o in parsed_orders[:25]
        ]

        return {"summary": summary, "preview": preview_rows, "parsed_orders": parsed_orders}

    @staticmethod
    def _build_financial_summary(
        *,
        channel_name: str,
        filename: str,
        total_rows: int,
        unique_orders: int,
        active_orders: List[Dict[str, Any]],
        skipped_duplicates: int,
        error_rows: int,
        warnings: List[str],
    ) -> Dict[str, Any]:
        """
        BR01: Realized revenue, fees, and True Net Profit are recognized strictly on Completed orders.
        Pending, Processing, Cancelled, and Refunded orders are imported for operational tracking
        but excluded from realized financial totals (matching RevenueDaily).
        """
        completed_orders = [o for o in active_orders if o["status"] == "Completed"]
        non_completed_orders = [o for o in active_orders if o["status"] != "Completed"]
        loss_orders = [o for o in completed_orders if o["is_loss"]]

        out_warnings = list(warnings)
        if non_completed_orders:
            note = (
                f"{len(non_completed_orders)} non-completed order(s) (Pending/Processing/Cancelled/Refunded) "
                "are excluded from realized True Net Profit & Revenue totals (BR01)."
            )
            if note not in out_warnings:
                out_warnings.append(note)

        return {
            "channel": channel_name,
            "filename": filename,
            "total_rows": total_rows,
            "unique_orders": unique_orders,
            "new_orders": len(active_orders),
            "completed_orders": len(completed_orders),
            "non_completed_orders": len(non_completed_orders),
            "skipped_duplicates": skipped_duplicates,
            "error_rows": error_rows,
            "loss_making_orders": len(loss_orders),
            "gross_revenue": round(sum(o["total_amount"] for o in completed_orders)),
            "total_discount": round(sum(o["discount_amount"] for o in completed_orders)),
            "net_revenue": round(sum(o["final_amount"] for o in completed_orders)),
            "total_cogs": round(sum(o["cogs"] for o in completed_orders)),
            "platform_fee": round(sum(o["platform_fee"] for o in completed_orders)),
            "shipping_fee_seller": round(sum(o["shipping_fee_seller"] for o in completed_orders)),
            "affiliate_fee": round(sum(o["affiliate_fee"] for o in completed_orders)),
            "total_fees": round(sum(o["total_fees"] for o in completed_orders)),
            "true_net_profit": round(sum(o["net_profit"] for o in completed_orders)),
            "warnings": out_warnings,
        }

    @classmethod
    def commit_import(
        cls,
        db: Session,
        file_bytes: bytes,
        filename: str,
        channel_preset: str,
        current_user: User,
    ) -> Dict[str, Any]:
        ws_id = int(current_user.workspace_id or 1)
        parsed = cls.parse_file(db, file_bytes, filename, channel_preset, workspace_id=ws_id)
        summary = parsed["summary"]
        parsed_orders = parsed["parsed_orders"]

        default_cat = (
            db.query(Category)
            .filter(Category.workspace_id == ws_id, Category.name == "Omnichannel")
            .first()
        )
        if not default_cat:
            default_cat = Category(
                workspace_id=ws_id,
                name="Omnichannel",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            db.add(default_cat)
            db.flush()

        products_by_sku = {p.sku.strip().upper(): p for p in db.query(Product).filter(Product.workspace_id == ws_id).all() if p.sku}
        customers_by_phone = {c.phone.strip(): c for c in db.query(Customer).filter(Customer.workspace_id == ws_id).all() if c.phone}
        customers_by_name = {c.name.strip().lower(): c for c in db.query(Customer).filter(Customer.workspace_id == ws_id).all() if c.name}

        now = datetime.utcnow()
        imported_count = 0
        concurrent_skipped = 0
        committed_orders: List[Dict[str, Any]] = []
        created_products = 0
        created_customers = 0

        for o_data in parsed_orders:
            if o_data["is_duplicate"]:
                continue

            # Resolve or create customer
            cust = None
            if o_data["customer_phone"]:
                cust = customers_by_phone.get(o_data["customer_phone"])
            if not cust:
                cust = customers_by_name.get(o_data["customer_name"].lower())
            if not cust:
                cust = Customer(
                    workspace_id=ws_id,
                    name=o_data["customer_name"],
                    phone=o_data["customer_phone"],
                    total_spending=0,
                    total_orders=0,
                    created_at=o_data["order_date"],
                    updated_at=now,
                )
                db.add(cust)
                db.flush()
                if cust.phone:
                    customers_by_phone[cust.phone] = cust
                customers_by_name[cust.name.lower()] = cust
                created_customers += 1

            # Savepoint per order: flush Order FIRST so concurrent duplicate (workspace_id, channel, external_order_code)
            # raises IntegrityError BEFORE mutating stock, customer spending, or RevenueDaily.
            nested = db.begin_nested()
            try:
                order = Order(
                    workspace_id=ws_id,
                    customer_id=cust.id,
                    staff_id=current_user.id,
                    channel=o_data["channel"],
                    external_order_code=o_data["external_order_code"] or None,
                    total_amount=o_data["total_amount"],
                    discount_amount=o_data["discount_amount"],
                    final_amount=o_data["final_amount"],
                    platform_fee=o_data["platform_fee"],
                    shipping_fee_seller=o_data["shipping_fee_seller"],
                    affiliate_fee=o_data["affiliate_fee"],
                    net_profit=o_data["net_profit"],
                    status=o_data["status"],
                    order_date=o_data["order_date"],
                    created_at=o_data["order_date"],
                    updated_at=now,
                )
                db.add(order)
                db.flush()
            except IntegrityError:
                nested.rollback()
                concurrent_skipped += 1
                continue

            try:
                for it in o_data["items"]:
                    sku = it["sku"]
                    prod = products_by_sku.get(sku)
                    if not prod:
                        prod = Product(
                            workspace_id=ws_id,
                            category_id=default_cat.id,
                            name=it["product_name"],
                            sku=sku,
                            cost_price=it["cost_price"],
                            base_price=it["unit_price"],
                            current_price=it["unit_price"],
                            stock_quantity=max(50, it["quantity"] * 5),
                            reorder_level=20,
                            status="Active",
                            created_at=now,
                            updated_at=now,
                        )
                        db.add(prod)
                        db.flush()
                        products_by_sku[sku] = prod
                        created_products += 1

                    db.add(OrderDetail(
                        order_id=order.id,
                        product_id=prod.id,
                        quantity=it["quantity"],
                        unit_price=it["unit_price"],
                        cost_price=it["cost_price"],
                        discount_amount=it["discount_amount"],
                        total=it["total"],
                        profit=it["profit"],
                    ))

                    if order.status == "Completed":
                        prod.stock_quantity = max(0, int(prod.stock_quantity or 0) - it["quantity"])
                        db.add(InventoryTransaction(
                            workspace_id=ws_id,
                            product_id=prod.id,
                            user_id=current_user.id,
                            type="OUT",
                            quantity=it["quantity"],
                            reference_type="order",
                            reference_id=order.id,
                            note=f"Imported {order.channel} #{order.external_order_code}",
                            created_at=o_data["order_date"],
                        ))

                db.add(Payment(
                    order_id=order.id,
                    payment_method=f"{order.channel} Settlement",
                    amount=o_data["final_amount"],
                    status="Paid" if order.status == "Completed" else ("Refunded" if order.status == "Refunded" else "Unpaid"),
                    paid_at=o_data["order_date"] if order.status == "Completed" else None,
                    created_at=o_data["order_date"],
                ))

                if order.status == "Completed":
                    cust.total_spending = float(cust.total_spending or 0) + float(order.final_amount)
                    cust.total_orders = int(cust.total_orders or 0) + 1
                    if not cust.last_purchase_date or o_data["order_date"] > cust.last_purchase_date:
                        cust.last_purchase_date = o_data["order_date"]

                    ord_day = o_data["order_date"].date()
                    daily = db.query(RevenueDaily).filter(
                        RevenueDaily.workspace_id == ws_id, RevenueDaily.date == ord_day
                    ).first()
                    if daily:
                        daily.total_revenue = float(daily.total_revenue or 0) + float(order.final_amount)
                        daily.total_profit = float(daily.total_profit or 0) + float(order.net_profit)
                        daily.total_orders = int(daily.total_orders or 0) + 1
                        daily.updated_at = now
                    else:
                        db.add(RevenueDaily(
                            workspace_id=ws_id,
                            date=ord_day,
                            total_revenue=float(order.final_amount),
                            total_profit=float(order.net_profit),
                            total_orders=1,
                            created_at=now,
                            updated_at=now,
                        ))

                nested.commit()
                imported_count += 1
                committed_orders.append(o_data)
            except Exception:
                nested.rollback()
                raise

        if concurrent_skipped > 0:
            base_warnings = [w for w in summary["warnings"] if "non-completed order(s)" not in w]
            summary = cls._build_financial_summary(
                channel_name=summary["channel"],
                filename=filename,
                total_rows=summary["total_rows"],
                unique_orders=summary["unique_orders"],
                active_orders=committed_orders,
                skipped_duplicates=summary["skipped_duplicates"] + concurrent_skipped,
                error_rows=summary["error_rows"],
                warnings=base_warnings,
            )

        batch = ImportBatch(
            workspace_id=ws_id,
            user_id=current_user.id,
            channel=summary["channel"],
            filename=filename,
            total_rows=summary["total_rows"],
            imported_orders=imported_count,
            skipped_duplicates=summary["skipped_duplicates"],
            error_rows=summary["error_rows"],
            total_revenue=summary["net_revenue"],
            total_fees=summary["total_fees"],
            net_profit=summary["true_net_profit"],
            created_at=now,
        )
        db.add(batch)

        if summary["loss_making_orders"] > 0:
            db.add(Notification(
                workspace_id=ws_id,
                type="order",
                severity="danger",
                title=f"Detected {summary['loss_making_orders']} negative-margin {summary['channel']} order(s) after fees",
                message=f"File {filename}: Total platform & shipping fees ₫{int(summary['total_fees']):,}. Inspect in Revenue & Margin.",
                target_page="revenue-analytics",
                created_at=now,
            ))

        db.commit()
        db.refresh(batch)

        # Trigger closed-loop RFM & AI engine refresh scoped strictly to this workspace
        if imported_count > 0:
            RfmService.recompute_all(db, workspace_id=ws_id)
            RecommendationEngine.generate_recommendations(db, workspace_id=ws_id)

        return {
            "message": f"Imported {imported_count} orders from {summary['channel']} successfully.",
            "batch_id": batch.id,
            "created_products": created_products,
            "created_customers": created_customers,
            "summary": summary,
        }

    @staticmethod
    def generate_template_excel(channel: str = "shopee") -> Tuple[bytes, str]:
        ch = channel.lower()
        today_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        yest_str = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S")

        if ch == "shopee":
            rows = [
                {
                    "Mã đơn hàng": "261201SP0001", "Trạng thái đơn hàng": "Hoàn thành", "Ngày đặt hàng": today_str,
                    "Tên người mua": "Nguyễn Minh Anh", "Số điện thoại": "0901234501",
                    "Mã SKU": "SKU-0001", "Tên sản phẩm": "Product 1 (Best)", "Số lượng": 2,
                    "Giá gốc": 450000, "Mã giảm giá của Shop": 30000,
                    "Phí cố định": 45000, "Phí Dịch Vụ": 54000, "Phí thanh toán": 25000,
                    "Phí vận chuyển người bán chịu": 18000, "Hoa hồng tiếp thị liên kết": 35000,
                },
                {
                    "Mã đơn hàng": "261201SP0002", "Trạng thái đơn hàng": "Hoàn thành", "Ngày đặt hàng": yest_str,
                    "Tên người mua": "Trần Quốc Bảo", "Số điện thoại": "0901234502",
                    "Mã SKU": "SKU-0002", "Tên sản phẩm": "Product 2 (Best)", "Số lượng": 1,
                    "Giá gốc": 320000, "Mã giảm giá của Shop": 60000,
                    "Phí cố định": 28000, "Phí Dịch Vụ": 32000, "Phí thanh toán": 12000,
                    "Phí vận chuyển người bán chịu": 25000, "Hoa hồng tiếp thị liên kết": 45000,
                },
            ]
            fname = "srms_template_shopee.xlsx"
        elif ch == "tiktok":
            rows = [
                {
                    "Order ID": "577890123401", "Order Status": "Completed", "Created Time": today_str,
                    "Buyer Username": "linh.shopper99", "Phone #": "0912345601",
                    "Seller SKU": "SKU-0003", "Product Name": "Product 3 (Best)", "Quantity": 2,
                    "SKU Unit Original Price": 380000, "SKU Seller Discount": 20000,
                    "Platform Commission Fee": 75000, "Shipping Fee": 22000, "Affiliate Commission": 60000,
                },
                {
                    "Order ID": "577890123402", "Order Status": "Completed", "Created Time": yest_str,
                    "Buyer Username": "hoang.nam.vn", "Phone #": "0912345602",
                    "Seller SKU": "SKU-0004", "Product Name": "Product 4 (Best)", "Quantity": 1,
                    "SKU Unit Original Price": 520000, "SKU Seller Discount": 50000,
                    "Platform Commission Fee": 56000, "Shipping Fee": 15000, "Affiliate Commission": 42000,
                },
            ]
            fname = "srms_template_tiktok.xlsx"
        elif ch == "kiotviet":
            rows = [
                {
                    "Mã hóa đơn": "HD008801", "Thời gian": today_str, "Trạng thái": "Hoàn thành",
                    "Khách hàng": "Lê Thu Hà", "Điện thoại": "0988112201",
                    "Mã hàng": "SKU-0005", "Tên hàng": "Product 5 (Best)", "Số lượng": 3,
                    "Đơn giá": 410000, "Giảm giá": 50000,
                },
            ]
            fname = "srms_template_kiotviet.xlsx"
        else:
            rows = [
                {
                    "order_code": "WEB-2026-001", "order_date": today_str, "channel": "Website / D2C",
                    "customer_name": "Phạm Gia Huy", "customer_phone": "0977334401",
                    "sku": "SKU-0001", "product_name": "Product 1 (Best)", "quantity": 2,
                    "unit_price": 450000, "cost_price": 260000, "discount_amount": 20000,
                    "platform_fee": 15000, "shipping_fee_seller": 20000, "affiliate_fee": 0, "status": "Completed",
                },
            ]
            fname = "srms_template_standard.xlsx"

        buf = io.BytesIO()
        pd.DataFrame(rows).to_excel(buf, index=False, engine="openpyxl")
        return buf.getvalue(), fname
