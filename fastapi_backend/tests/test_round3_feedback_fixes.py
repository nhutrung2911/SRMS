import asyncio
import io
from datetime import datetime, timedelta, date
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal
from app.models import Order, Product, RevenueDaily, ImportBatch
from app.routers.imports import _read_upload_bounded, UPLOAD_CHUNK_BYTES
from app.services.import_service import OmnichannelImportService
from app.tenant import tenant_context


# =============================================================================
# 1. ORDER LIFECYCLE STATE MACHINE (P1)
# =============================================================================
def test_order_state_machine_rejects_invalid_statuses_and_transitions(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    a = two_workspaces["A"]

    # 1a. Schema rejects arbitrary status strings
    bad_schema = client.put(
        f"/api/orders/{a['pending_order_id']}",
        json={"status": "ShippedBogusStatus"},
        headers=headers_a,
    )
    assert bad_schema.status_code == 422

    # 1b. Pending -> Refunded is illegal (must complete first)
    assert client.put(
        f"/api/orders/{a['pending_order_id']}",
        json={"status": "Refunded"},
        headers=headers_a,
    ).status_code == 422

    # 1c. Completed -> Cancelled is illegal (must use Refunded so stock & revenue reverse)
    comp_to_cancel = client.put(
        f"/api/orders/{a['completed_order_id']}",
        json={"status": "Cancelled"},
        headers=headers_a,
    )
    assert comp_to_cancel.status_code == 422

    # Verify stock & past RevenueDaily were NOT corrupted
    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            p1 = db.query(Product).filter(Product.id == a["product_id"]).first()
            rev_past = db.query(RevenueDaily).filter(RevenueDaily.date == a["past_day"]).first()
            assert p1.stock_quantity == 50
            assert float(rev_past.total_revenue) == 500_000.0
    finally:
        db.close()

    # 1d. Valid progression: Pending -> Processing -> Completed -> Refunded
    assert client.put(f"/api/orders/{a['pending_order_id']}", json={"status": "Processing"}, headers=headers_a).status_code == 200
    assert client.put(f"/api/orders/{a['pending_order_id']}", json={"status": "Completed"}, headers=headers_a).status_code == 200
    assert client.put(f"/api/orders/{a['pending_order_id']}", json={"status": "Refunded"}, headers=headers_a).status_code == 200

    # 1e. Terminal state Refunded -> Completed MUST be rejected (no double stock deduction / revenue inflation)
    assert client.put(f"/api/orders/{a['pending_order_id']}", json={"status": "Completed"}, headers=headers_a).status_code == 422
    assert client.put(f"/api/orders/{a['pending_order_id']}", json={"status": "Cancelled"}, headers=headers_a).status_code == 422

    # 1f. Terminal state Cancelled -> Completed MUST be rejected
    c_resp = client.post(
        "/api/orders",
        json={"customer_id": a["customer_id"], "payment_method": "Cash", "items": [{"product_id": a["product_id"], "quantity": 1}]},
        headers=headers_a,
    )
    new_ord_id = c_resp.json()["id"]
    assert client.put(f"/api/orders/{new_ord_id}", json={"status": "Cancelled"}, headers=headers_a).status_code == 200
    assert client.put(f"/api/orders/{new_ord_id}", json={"status": "Completed"}, headers=headers_a).status_code == 422


# =============================================================================
# 2. MARKETPLACE ORDER REFUND REVERSES EXACT NET_PROFIT AFTER FEES (P1)
# =============================================================================
def test_marketplace_order_refund_reverses_exact_net_profit_after_fees(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    target_date = (date.today() - timedelta(days=3)).strftime("%Y-%m-%d")
    target_day_obj = datetime.strptime(target_date, "%Y-%m-%d").date()

    # Gross rev = 400k, COGS = 100k => gross profit = 300k; fees = 45k + 15k = 60k => net_profit = 240k
    csv_bytes = (
        "order_code,sku,product_name,quantity,unit_price,cost_price,platform_fee,shipping_fee_seller,order_date,status,customer_name\n"
        f"SP-FEE-REF-01,ALPHA-SKU-001,ALPHA_Flagship_Product,1,400000,100000,45000,15000,{target_date},Completed,Marketplace Buyer\n"
    ).encode("utf-8")

    imp = client.post(
        "/api/imports/commit",
        data={"channel": "shopee"},
        files={"file": ("fee_order.csv", io.BytesIO(csv_bytes), "text/csv")},
        headers=headers_a,
    )
    assert imp.status_code == 201, imp.text

    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            ord_obj = db.query(Order).filter(Order.external_order_code == "SP-FEE-REF-01").first()
            assert ord_obj is not None
            assert float(ord_obj.net_profit) == 240_000.0
            ord_id = ord_obj.id

            rd_before = db.query(RevenueDaily).filter(RevenueDaily.date == target_day_obj).first()
            assert rd_before is not None
            assert float(rd_before.total_revenue) == 400_000.0
            assert float(rd_before.total_profit) == 240_000.0
    finally:
        db.close()

    # Refund the marketplace order -> total_profit MUST return to 0.00 (NOT -60,000!)
    ref = client.put(f"/api/orders/{ord_id}", json={"status": "Refunded"}, headers=headers_a)
    assert ref.status_code == 200, ref.text

    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            rd_after = db.query(RevenueDaily).filter(RevenueDaily.date == target_day_obj).first()
            assert float(rd_after.total_revenue) == 0.0
            assert float(rd_after.total_profit) == 0.0
            assert int(rd_after.total_orders) == 0
    finally:
        db.close()


# =============================================================================
# 3. UNIQUE CONSTRAINT & SAVEPOINT IDEMPOTENCY ON CONCURRENT IMPORT (P1)
# =============================================================================
def test_import_unique_constraint_prevents_concurrent_duplicate_race(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    a = two_workspaces["A"]
    race_date = (date.today() - timedelta(days=4)).strftime("%Y-%m-%d")
    race_day_obj = datetime.strptime(race_date, "%Y-%m-%d").date()

    # 3a. Direct DB UniqueConstraint check on (workspace_id, channel, external_order_code)
    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            o1 = Order(
                workspace_id=ws_a, customer_id=a["customer_id"], channel="Shopee",
                external_order_code="DB-UQ-001", total_amount=100, final_amount=100, status="Pending",
            )
            o2 = Order(
                workspace_id=ws_a, customer_id=a["customer_id"], channel="Shopee",
                external_order_code="DB-UQ-001", total_amount=100, final_amount=100, status="Pending",
            )
            db.add_all([o1, o2])
            with pytest.raises(IntegrityError):
                db.flush()
            db.rollback()
    finally:
        db.close()

    # 3b. Simulate race condition: Worker 1 commits RACE-ORD-77 AFTER Worker 2's parse_file ran!
    csv_bytes = (
        "order_code,sku,product_name,quantity,unit_price,cost_price,platform_fee,order_date,status,customer_name\n"
        f"RACE-ORD-77,ALPHA-SKU-001,ALPHA_Flagship_Product,2,250000,100000,20000,{race_date},Completed,Race Buyer\n"
    ).encode("utf-8")

    orig_parse = OmnichannelImportService.parse_file

    def parse_then_simulate_concurrent_insert(db_sess, file_bytes, filename, channel_preset="shopee", workspace_id=None):
        parsed = orig_parse(db_sess, file_bytes, filename, channel_preset, workspace_id=workspace_id)
        # Parsed BEFORE rival committed -> is_duplicate is False!
        assert parsed["parsed_orders"][0]["is_duplicate"] is False

        # Now rival request commits the exact same external_order_code in another session
        rival_db = SessionLocal()
        try:
            with tenant_context(ws_a):
                rival_ord = Order(
                    workspace_id=ws_a,
                    customer_id=a["customer_id"],
                    channel="Shopee",
                    external_order_code="RACE-ORD-77",
                    total_amount=500_000,
                    final_amount=500_000,
                    platform_fee=20_000,
                    net_profit=280_000,
                    status="Completed",
                    order_date=datetime.strptime(race_date, "%Y-%m-%d"),
                )
                rival_db.add(rival_ord)
                rival_db.add(RevenueDaily(
                    workspace_id=ws_a,
                    date=race_day_obj,
                    total_revenue=500_000,
                    total_profit=280_000,
                    total_orders=1,
                ))
                rival_db.commit()
        finally:
            rival_db.close()

        return parsed

    with patch.object(OmnichannelImportService, "parse_file", side_effect=parse_then_simulate_concurrent_insert):
        resp = client.post(
            "/api/imports/commit",
            data={"channel": "shopee"},
            files={"file": ("race.csv", io.BytesIO(csv_bytes), "text/csv")},
            headers=headers_a,
        )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["summary"]["skipped_duplicates"] == 1
    assert body["summary"]["new_orders"] == 0
    assert body["summary"]["true_net_profit"] == 0

    # Verify RevenueDaily & Product stock were NOT double-counted!
    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            cnt = db.query(Order).filter(Order.external_order_code == "RACE-ORD-77").count()
            assert cnt == 1
            rd = db.query(RevenueDaily).filter(RevenueDaily.date == race_day_obj).first()
            assert float(rd.total_revenue) == 500_000.0
            assert int(rd.total_orders) == 1
            prod = db.query(Product).filter(Product.id == a["product_id"]).first()
            assert prod.stock_quantity == 50  # Rival didn't deduct, and savepoint skipped before deducting
    finally:
        db.close()


# =============================================================================
# 4. REJECT LEGACY .XLS FILES (P1)
# =============================================================================
def test_import_rejects_legacy_xls_format(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    fake_xls = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1legacy-biff8"

    r_prev = client.post(
        "/api/imports/preview",
        data={"channel": "shopee"},
        files={"file": ("orders_2026.xls", io.BytesIO(fake_xls), "application/vnd.ms-excel")},
        headers=headers_a,
    )
    assert r_prev.status_code == 422
    assert ".xls" in r_prev.json()["detail"]

    r_comm = client.post(
        "/api/imports/commit",
        data={"channel": "shopee"},
        files={"file": ("orders_2026.xls", io.BytesIO(fake_xls), "application/vnd.ms-excel")},
        headers=headers_a,
    )
    assert r_comm.status_code == 422

    with pytest.raises(ValueError, match=r"\.xls"):
        OmnichannelImportService._read_dataframe(fake_xls, "orders_2026.xls")


# =============================================================================
# 5. CHUNKED UPLOAD SIZE LIMIT ABORTS EARLY WITHOUT READING FULL STREAM (P1)
# =============================================================================
def test_import_chunked_size_limit_aborts_early_without_reading_entire_stream(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]

    # 5a. Unit test proving _read_upload_bounded stops reading immediately upon exceeding max_bytes
    class InstrumentedHugeUpload:
        def __init__(self, total_bytes: int):
            self.total_bytes = total_bytes
            self.bytes_read = 0

        async def read(self, size: int = -1) -> bytes:
            if size < 0:
                self.bytes_read = self.total_bytes
                return b"x" * self.total_bytes
            rem = self.total_bytes - self.bytes_read
            take = min(size, rem)
            self.bytes_read += take
            return b"x" * take

    huge = InstrumentedHugeUpload(total_bytes=50 * 1024 * 1024)  # 50 MB virtual stream
    max_allowed = 128 * 1024  # 128 KB cap
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(_read_upload_bounded(huge, max_bytes=max_allowed))
    assert exc_info.value.status_code == 413
    # Must abort on the 3rd 64KB chunk (192 KB read), NEVER reading 50 MB into RAM!
    assert huge.bytes_read <= max_allowed + UPLOAD_CHUNK_BYTES

    # 5b. Endpoint integration test returning 413
    big_csv = b"a" * 4096
    with patch("app.routers.imports.settings.MAX_UPLOAD_BYTES", 1024):
        r1 = client.post(
            "/api/imports/preview",
            data={"channel": "shopee"},
            files={"file": ("too_big.csv", io.BytesIO(big_csv), "text/csv")},
            headers=headers_a,
        )
        r2 = client.post(
            "/api/imports/commit",
            data={"channel": "shopee"},
            files={"file": ("too_big.csv", io.BytesIO(big_csv), "text/csv")},
            headers=headers_a,
        )
        assert r1.status_code == 413
        assert r2.status_code == 413


# =============================================================================
# 6. BATCH TRUE NET PROFIT ONLY COUNTS COMPLETED ORDERS (P1)
# =============================================================================
def test_import_batch_true_net_profit_counts_only_completed_orders(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    ord_date = (date.today() - timedelta(days=2)).strftime("%Y-%m-%d")

    # 1 Completed (rev=300k, cogs=100k, fee=30k => net_profit=170k)
    # 1 Pending   (rev=500k, cogs=200k, fee=50k => unrealized 250k)
    # 1 Cancelled (rev=400k, cogs=150k, fee=40k => unrealized 210k)
    csv_bytes = (
        "order_code,sku,product_name,quantity,unit_price,cost_price,platform_fee,order_date,status,customer_name\n"
        f"MIX-COMP-1,SKU-M1,Item M1,1,300000,100000,30000,{ord_date},Completed,Buyer 1\n"
        f"MIX-PEND-2,SKU-M1,Item M1,1,500000,200000,50000,{ord_date},Pending,Buyer 2\n"
        f"MIX-CANC-3,SKU-M1,Item M1,1,400000,150000,40000,{ord_date},Cancelled,Buyer 3\n"
    ).encode("utf-8")

    comm = client.post(
        "/api/imports/commit",
        data={"channel": "shopee"},
        files={"file": ("mixed_statuses.csv", io.BytesIO(csv_bytes), "text/csv")},
        headers=headers_a,
    )
    assert comm.status_code == 201, comm.text
    body = comm.json()
    s = body["summary"]
    assert s["new_orders"] == 3
    assert s["completed_orders"] == 1
    assert s["non_completed_orders"] == 2
    assert s["net_revenue"] == 300_000
    assert s["total_fees"] == 30_000
    assert s["true_net_profit"] == 170_000

    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            batch = db.query(ImportBatch).filter(ImportBatch.id == body["batch_id"]).first()
            assert float(batch.total_revenue) == 300_000.0
            assert float(batch.net_profit) == 170_000.0
    finally:
        db.close()


# =============================================================================
# 7. FORECAST ZERO-FILLS MISSING CALENDAR DAYS & WALK-FORWARD BACKTESTS (P2)
# =============================================================================
def test_forecast_zero_fills_missing_days_and_uses_walk_forward_backtest(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    today = date.today()

    # Replace Workspace A's RevenueDaily with 2 sparse spikes 14 days apart (13 zero-revenue days in between!)
    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            db.query(RevenueDaily).delete()
            db.add(RevenueDaily(workspace_id=ws_a, date=today - timedelta(days=15), total_revenue=1_000_000, total_profit=400_000, total_orders=4))
            db.add(RevenueDaily(workspace_id=ws_a, date=today - timedelta(days=1), total_revenue=1_000_000, total_profit=400_000, total_orders=4))
            db.commit()
    finally:
        db.close()

    resp = client.get("/api/forecast?period=next7", headers=headers_a)
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    # 1. Actual series must contain zero-filled days (15 calendar days total: 2 spikes + 13 zeros)
    actual_points = [pt for pt in payload["data"] if pt["actual"] is not None]
    assert len(actual_points) == 15
    zero_days = [pt for pt in actual_points if pt["actual"] == 0.0]
    assert len(zero_days) == 13

    # 2. Because 13 of 15 days had 0 revenue, 7-day expected total must be far below naive 7 * 1,000,000
    assert payload["summary"]["expected"] < 3_000_000

    # 3. Walk-forward out-of-sample backtest metadata is present and cumulative band < naive linear sum
    bt = payload["backtest"]
    assert bt["samples"] >= 7
    assert bt["rmse"] > 0
    assert bt["interval_method"] == "walk_forward_ar1_prediction_band"

    forecast_points = [pt for pt in payload["data"] if pt["forecast"] is not None]
    naive_linear_halfwidth = sum((pt["upper"] - pt["forecast"]) for pt in forecast_points)
    correlated_period_halfwidth = payload["summary"]["high"] - payload["summary"]["expected"]
    assert correlated_period_halfwidth < naive_linear_halfwidth
