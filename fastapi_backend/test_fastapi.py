from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import (
    Product, Customer, CustomerSegment, Order, OrderDetail, Payment,
    InventoryTransaction, Promotion, Recommendation, User, ActivityLog, SystemSetting
)

client = TestClient(app)

def run_tests():
    print("=== Testing SRMS Phase 1 FastAPI Suite (RBAC, Dynamic RFM, Auto AI, Real Admin APIs) ===")

    # 1. Root
    res = client.get("/")
    assert res.status_code == 200
    print("[PASS] 1. Root GET / -> version", res.json().get("version"))

    # 2. Logins (also updates last_login_at)
    admin_res = client.post("/api/login", json={"email": "admin@srms.com", "password": "password"}).json()
    staff_res = client.post("/api/login", json={"email": "staff1@srms.com", "password": "password"}).json()
    mgr_res = client.post("/api/login", json={"email": "manager@srms.com", "password": "password"}).json()
    cs_res = client.post("/api/login", json={"email": "cs@srms.com", "password": "password"}).json()

    admin_headers = {"Authorization": f"Bearer {admin_res['token']}"}
    staff_headers = {"Authorization": f"Bearer {staff_res['token']}"}
    mgr_headers = {"Authorization": f"Bearer {mgr_res['token']}"}
    cs_headers = {"Authorization": f"Bearer {cs_res['token']}"}
    print("[PASS] 2. Multi-role JWT Logins verified (Admin, Manager, Staff, CS)")

    # 3. Real Users Management API & Self-Protection
    assert client.get("/api/users", headers=staff_headers).status_code == 403
    assert client.get("/api/users", headers=mgr_headers).status_code == 403
    users_list = client.get("/api/users", headers=admin_headers)
    assert users_list.status_code == 200
    assert users_list.json()["stats"]["total"] >= 6

    # Admin cannot deactivate self
    admin_id = admin_res["user"]["id"]
    assert client.put(f"/api/users/{admin_id}", json={"status": "Inactive"}, headers=admin_headers).status_code == 422

    # Admin creates & updates a temporary user
    u_create = client.post("/api/users", json={
        "name": "[Test] Temp Staff",
        "email": "temp_phase1@srms.com",
        "role": "staff",
        "password": "password123"
    }, headers=admin_headers)
    assert u_create.status_code == 201, u_create.text
    temp_user_id = u_create.json()["user"]["id"]

    u_upd = client.put(f"/api/users/{temp_user_id}", json={"role": "manager", "status": "Inactive"}, headers=admin_headers)
    assert u_upd.status_code == 200
    assert u_upd.json()["user"]["role"] == "manager"
    # Locked user cannot login
    assert client.post("/api/login", json={"email": "temp_phase1@srms.com", "password": "password123"}).status_code == 403
    print("[PASS] 3. Real Users CRUD, RBAC & Account Lock verified")

    # 4. Real Database-Persisted Settings & Telemetry
    assert client.get("/api/settings", headers=mgr_headers).status_code == 403
    s_get = client.get("/api/settings", headers=admin_headers)
    assert s_get.status_code == 200
    orig_settings = s_get.json()["settings"]
    assert s_get.json()["telemetry"]["products_count"] >= 50

    s_put = client.put("/api/settings", json={
        "general": {**orig_settings["general"], "companyName": "SRMS Phase 1 Verified"}
    }, headers=admin_headers)
    assert s_put.status_code == 200
    assert client.get("/api/settings", headers=admin_headers).json()["settings"]["general"]["companyName"] == "SRMS Phase 1 Verified"
    # Restore original settings
    client.put("/api/settings", json=orig_settings, headers=admin_headers)
    print("[PASS] 4. Real Workspace Settings DB persistence & live telemetry verified")

    # 5. Global Search (RBAC-aware) & Live Notifications
    admin_search = client.get("/api/search?q=Customer", headers=admin_headers).json()["results"]
    staff_search = client.get("/api/search?q=Customer", headers=staff_headers).json()["results"]
    assert any(r["category"] == "Customer" for r in admin_search)
    assert not any(r["category"] == "Customer" for r in staff_search), "Staff must not see Customer RFM profiles in search!"

    notif_res = client.get("/api/notifications", headers=admin_headers)
    assert notif_res.status_code == 200
    assert "items" in notif_res.json()
    print("[PASS] 5. Global Search (strict RBAC isolation) & Live Notifications verified")

    # 6. Server-Side Pagination & Rich Product Detail Analytics
    ord_paged = client.get("/api/orders?page=1&per_page=10", headers=staff_headers).json()
    assert "data" in ord_paged and len(ord_paged["data"]) <= 10 and ord_paged["total"] >= 50

    prod_paged = client.get("/api/products?page=1&per_page=10", headers=staff_headers).json()
    assert "data" in prod_paged and len(prod_paged["data"]) == 10
    prod_flat = client.get("/api/products", headers=staff_headers).json()
    assert isinstance(prod_flat, list) and len(prod_flat) >= 50

    prod_detail = client.get("/api/products/1", headers=admin_headers).json()
    assert "analytics" in prod_detail and len(prod_detail["analytics"]["weekly_trend"]) == 12
    print("[PASS] 6. Server-side Pagination & 12-week Product Detail Analytics verified")

    # 7. Closed-Loop Order -> Dynamic RFM Recompute -> Refund Restoration
    new_c = client.post("/api/customers", json={"name": "[Test] RFM Dynamic Cust", "phone": "0911223344"}, headers=staff_headers)
    assert new_c.status_code == 201
    assert new_c.json()["customer_id"] == new_c.json()["id"]
    new_cust_id = new_c.json()["customer_id"]

    db = SessionLocal()
    prod1 = db.query(Product).filter(Product.id == 1).first()
    stock_before = prod1.stock_quantity
    db.close()

    ord_c = client.post("/api/orders", json={
        "customer_id": new_cust_id,
        "payment_method": "Cash",
        "items": [{"product_id": 1, "quantity": 2}]
    }, headers=staff_headers)
    assert ord_c.status_code == 201
    order_id = ord_c.json()["id"]

    assert client.put(f"/api/orders/{order_id}", json={"status": "Completed"}, headers=staff_headers).status_code == 200
    # Verify RFM segment was dynamically computed
    cust_det = client.get(f"/api/customers/{new_cust_id}", headers=cs_headers).json()["customer"]
    assert cust_det["total_orders"] == 1 and cust_det["rfm"]["r_score"] >= 4

    # Refund by Manager
    assert client.put(f"/api/orders/{order_id}", json={"status": "Refunded"}, headers=mgr_headers).status_code == 200
    db = SessionLocal()
    assert db.query(Product).filter(Product.id == 1).first().stock_quantity == stock_before
    db.close()
    print("[PASS] 7. Closed-Loop ACID Order + Automatic Dynamic RFM Recompute verified")

    # 8. Auto AI Recommendation Scan & Real 1-Click Execution
    scan_res = client.post("/api/recommendations/generate", headers=mgr_headers)
    assert scan_res.status_code == 200

    # Create a controlled restock recommendation and execute it via 1-click Apply
    db = SessionLocal()
    test_rec = Recommendation(
        type="Inventory",
        target_type="product",
        target_id=1,
        reason="[Test] Stock buffer test",
        recommended_action="Restock 10 units",
        action_payload={"action_type": "restock_inventory", "quantity": 10},
        status="Pending",
    )
    db.add(test_rec)
    db.commit()
    db.refresh(test_rec)
    rec_id = test_rec.id
    db.close()

    apply_res = client.post(f"/api/recommendations/{rec_id}/apply", headers=mgr_headers)
    assert apply_res.status_code == 200, apply_res.text
    db = SessionLocal()
    p_after_rec = db.query(Product).filter(Product.id == 1).first()
    assert p_after_rec.stock_quantity == stock_before + 10
    # Revert stock back to exact original value
    p_after_rec.stock_quantity = stock_before
    db.commit()
    db.close()
    print("[PASS] 8. Auto AI Scan & Real 1-Click Execution (DB mutated & verified) passed")

    # 9. Seasonal EWMA Forecast
    fc_res = client.get("/api/forecast?period=next30", headers=admin_headers)
    assert fc_res.status_code == 200
    fc_pts = [pt["forecast"] for pt in fc_res.json()["data"] if pt["forecast"] is not None]
    assert len(set(fc_pts)) > 1, "Seasonal forecast should reflect weekday/weekend variation, not a flat line!"
    print("[PASS] 9. Seasonal Day-of-Week EWMA Forecast verified (non-flat curve)")

    # Clean up all temporary test records so demo DB stays spotless
    db = SessionLocal()
    db.query(InventoryTransaction).filter(InventoryTransaction.reference_id.in_([order_id, rec_id])).delete(synchronize_session=False)
    db.query(Payment).filter(Payment.order_id == order_id).delete(synchronize_session=False)
    db.query(OrderDetail).filter(OrderDetail.order_id == order_id).delete(synchronize_session=False)
    db.query(Order).filter(Order.id == order_id).delete(synchronize_session=False)
    db.query(CustomerSegment).filter(CustomerSegment.customer_id == new_cust_id).delete(synchronize_session=False)
    db.query(Customer).filter(Customer.id == new_cust_id).delete(synchronize_session=False)
    db.query(Recommendation).filter(Recommendation.id == rec_id).delete(synchronize_session=False)
    db.query(ActivityLog).filter(ActivityLog.description.like("%temp_phase1@srms.com%")).delete(synchronize_session=False)
    db.query(User).filter(User.id == temp_user_id).delete(synchronize_session=False)
    db.commit()
    db.close()
    print("[PASS] 10. All temporary test records cleaned up cleanly")

    print("\n================================================================")
    print(">>> ALL 10 PHASE 1 END-TO-END CHECKS PASSED 100% FLAWLESSLY! <<<")
    print("================================================================")

if __name__ == "__main__":
    run_tests()
