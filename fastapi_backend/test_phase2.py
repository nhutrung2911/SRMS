from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import (
    Order, OrderDetail, Payment, InventoryTransaction,
    Customer, CustomerSegment, ImportBatch, ActivityLog, Notification, Product
)

client = TestClient(app)

def run_phase2_tests():
    print("=== Testing SRMS Phase 2 (Omnichannel Excel Importer & True Net Profit Waterfall) ===")

    admin_tok = client.post("/api/login", json={"email": "admin@srms.com", "password": "password"}).json()["token"]
    mgr_tok = client.post("/api/login", json={"email": "manager@srms.com", "password": "password"}).json()["token"]
    staff_tok = client.post("/api/login", json={"email": "staff1@srms.com", "password": "password"}).json()["token"]

    admin_h = {"Authorization": f"Bearer {admin_tok}"}
    mgr_h = {"Authorization": f"Bearer {mgr_tok}"}
    staff_h = {"Authorization": f"Bearer {staff_tok}"}

    # 1. RBAC: Staff blocked from template download & preview
    assert client.get("/api/imports/template/shopee", headers=staff_h).status_code == 403
    print("[PASS] 1. RBAC: Staff blocked from Omnichannel Imports -> 403")

    # 2. Download Shopee Sample Excel Template
    tpl_res = client.get("/api/imports/template/shopee", headers=mgr_h)
    assert tpl_res.status_code == 200
    assert len(tpl_res.content) > 1000
    excel_bytes = tpl_res.content
    print(f"[PASS] 2. Downloaded Shopee sample Excel template ({len(excel_bytes)} bytes)")

    # Record initial stock of SKU-0001 and SKU-0002 to restore after cleanup
    db = SessionLocal()
    p1 = db.query(Product).filter(Product.sku == "SKU-0001").first()
    p2 = db.query(Product).filter(Product.sku == "SKU-0002").first()
    p1_stock = p1.stock_quantity if p1 else 0
    p2_stock = p2.stock_quantity if p2 else 0
    db.close()

    # 3. Preview Shopee Excel File
    prev_res = client.post(
        "/api/imports/preview",
        data={"channel": "shopee"},
        files={"file": ("srms_template_shopee.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=mgr_h,
    )
    assert prev_res.status_code == 200, prev_res.text
    summary = prev_res.json()["summary"]
    assert summary["new_orders"] == 2
    assert summary["total_fees"] > 0
    print(f"[PASS] 3. Preview parsed 2 Shopee orders: Revenue={summary['net_revenue']:,}đ, Fees={summary['total_fees']:,}đ, NetProfit={summary['true_net_profit']:,}đ, LossOrders={summary['loss_making_orders']}")

    # 4. Commit Import to DB
    commit_res = client.post(
        "/api/imports/commit",
        data={"channel": "shopee"},
        files={"file": ("srms_template_shopee.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=mgr_h,
    )
    assert commit_res.status_code == 201, commit_res.text
    batch_id = commit_res.json()["batch_id"]
    print(f"[PASS] 4. Committed Shopee batch #{batch_id} to MySQL & updated RFM")

    # 5. Re-upload SAME file -> Verify 100% Deduplication
    dup_res = client.post(
        "/api/imports/preview",
        data={"channel": "shopee"},
        files={"file": ("srms_template_shopee.xlsx", excel_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=mgr_h,
    )
    assert dup_res.status_code == 200
    assert dup_res.json()["summary"]["skipped_duplicates"] == 2
    assert dup_res.json()["summary"]["new_orders"] == 0
    print("[PASS] 5. Duplicate detection verified (2/2 skipped on re-upload)")

    # 6. Verify True Net Profit Waterfall & Channel Breakdown on Revenue Analytics
    rev_res = client.get("/api/analytics/revenue?range=30_days", headers=admin_h)
    assert rev_res.status_code == 200
    rev_data = rev_res.json()
    assert len(rev_data["profit_waterfall"]) == 6
    shopee_ch = [c for c in rev_data["channel_breakdown"] if c["channel"] == "Shopee"]
    assert len(shopee_ch) == 1 and shopee_ch[0]["orders"] >= 2 and shopee_ch[0]["total_fees"] > 0
    print(f"[PASS] 6. Revenue Analytics Waterfall (6 steps) & Shopee Channel Breakdown verified (Fee Ratio: {shopee_ch[0]['fee_ratio_pct']}%)")

    # 7. Verify Orders Channel filter
    ord_res = client.get("/api/orders?channel=Shopee", headers=admin_h)
    assert ord_res.status_code == 200 and ord_res.json()["total"] >= 2
    print("[PASS] 7. Orders API channel filter (?channel=Shopee) verified")

    # 8. Clean up temporary Shopee test records
    db = SessionLocal()
    test_codes = ["261201SP0001", "261201SP0002"]
    test_orders = db.query(Order).filter(Order.external_order_code.in_(test_codes)).all()
    test_oids = [o.id for o in test_orders]
    test_cids = [o.customer_id for o in test_orders]
    if test_oids:
        db.query(InventoryTransaction).filter(InventoryTransaction.reference_id.in_(test_oids)).delete(synchronize_session=False)
        db.query(Payment).filter(Payment.order_id.in_(test_oids)).delete(synchronize_session=False)
        db.query(OrderDetail).filter(OrderDetail.order_id.in_(test_oids)).delete(synchronize_session=False)
        db.query(Order).filter(Order.id.in_(test_oids)).delete(synchronize_session=False)
    if test_cids:
        db.query(CustomerSegment).filter(CustomerSegment.customer_id.in_(test_cids)).delete(synchronize_session=False)
        db.query(Customer).filter(Customer.id.in_(test_cids)).delete(synchronize_session=False)
    db.query(ImportBatch).filter(ImportBatch.id == batch_id).delete(synchronize_session=False)
    db.query(ActivityLog).filter(ActivityLog.subject_type == "import", ActivityLog.subject_id == batch_id).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.message.like("%srms_template_shopee.xlsx%")).delete(synchronize_session=False)
    if p1:
        db.query(Product).filter(Product.sku == "SKU-0001").update({"stock_quantity": p1_stock})
    if p2:
        db.query(Product).filter(Product.sku == "SKU-0002").update({"stock_quantity": p2_stock})
    db.commit()
    db.close()
    print("[PASS] 8. Temporary Phase 2 test records cleaned up cleanly")

    print("\n=====================================================================")
    print(">>> ALL 8 PHASE 2 OMNICHANNEL & PROFIT WATERFALL TESTS PASSED 100%! <<<")
    print("=====================================================================")

if __name__ == "__main__":
    run_phase2_tests()
