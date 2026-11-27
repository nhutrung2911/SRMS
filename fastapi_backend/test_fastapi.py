from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Product, Customer, Order, OrderDetail, InventoryTransaction, Promotion, Recommendation

client = TestClient(app)

def run_tests():
    print("=== Testing FastAPI Endpoints & RBAC ===")

    # 1. Root
    res = client.get("/")
    assert res.status_code == 200, f"Root failed: {res.text}"
    print("[PASS] Root GET /")

    # 2. Logins
    admin_res = client.post("/api/login", json={"email": "admin@srms.com", "password": "password"}).json()
    staff_res = client.post("/api/login", json={"email": "staff1@srms.com", "password": "password"}).json()
    mgr_res = client.post("/api/login", json={"email": "manager@srms.com", "password": "password"}).json()
    cs_res = client.post("/api/login", json={"email": "cs@srms.com", "password": "password"}).json()

    admin_headers = {"Authorization": f"Bearer {admin_res['token']}"}
    staff_headers = {"Authorization": f"Bearer {staff_res['token']}"}
    mgr_headers = {"Authorization": f"Bearer {mgr_res['token']}"}
    cs_headers = {"Authorization": f"Bearer {cs_res['token']}"}

    print("[PASS] Logins: Admin, Staff, Manager, CS verified")

    # 3. RBAC checks on Customers
    # Staff cannot view customer detail
    assert client.get("/api/customers/1", headers=staff_headers).status_code == 403
    print("[PASS] Staff blocked from GET /api/customers/1 -> 403")

    # Admin and CS can view customer detail
    assert client.get("/api/customers/1", headers=admin_headers).status_code == 200
    assert client.get("/api/customers/1", headers=cs_headers).status_code == 200
    print("[PASS] Admin & CS allowed GET /api/customers/1 -> 200")

    # Staff CAN create customer
    new_c_res = client.post("/api/customers", json={"name": "[Test] New Cust FastApi", "phone": "0988776655"}, headers=staff_headers)
    assert new_c_res.status_code == 201, f"Staff create customer failed: {new_c_res.text}"
    new_cust_id = new_c_res.json()["customer"]["id"]
    print(f"[PASS] Staff created customer ID {new_cust_id}")

    # CS updates customer contact
    update_res = client.put(f"/api/customers/{new_cust_id}", json={"address": "123 Python Street"}, headers=cs_headers)
    assert update_res.status_code == 200
    print(f"[PASS] CS updated customer ID {new_cust_id} address")

    # Staff CANNOT update customer
    assert client.put(f"/api/customers/{new_cust_id}", json={"address": "Hacked"}, headers=staff_headers).status_code == 403
    print("[PASS] Staff blocked from updating customer -> 403")

    # 4. ACID Order Lifecycle: Staff creates order -> completes -> Manager refunds
    db = SessionLocal()
    prod = db.query(Product).filter(Product.id == 1).first()
    stock_before = prod.stock_quantity
    db.close()

    order_payload = {
        "customer_id": new_cust_id,
        "payment_method": "Cash",
        "items": [{"product_id": 1, "quantity": 2}]
    }
    create_ord_res = client.post("/api/orders", json=order_payload, headers=staff_headers)
    assert create_ord_res.status_code == 201, f"Order create failed: {create_ord_res.text}"
    order_id = create_ord_res.json()["id"]
    print(f"[PASS] Staff created order #{order_id} (2x Product #1)")

    # Staff completes order
    complete_res = client.put(f"/api/orders/{order_id}", json={"status": "Completed"}, headers=staff_headers)
    assert complete_res.status_code == 200, f"Complete order failed: {complete_res.text}"

    db = SessionLocal()
    prod_after = db.query(Product).filter(Product.id == 1).first()
    assert prod_after.stock_quantity == stock_before - 2, f"Expected {stock_before - 2}, got {prod_after.stock_quantity}"
    db.close()
    print(f"[PASS] Order completed: Stock decremented by 2 ({stock_before} -> {prod_after.stock_quantity})")

    # Staff cannot cancel/refund (Manager or Admin only)
    assert client.put(f"/api/orders/{order_id}", json={"status": "Refunded"}, headers=staff_headers).status_code == 403
    print("[PASS] Staff blocked from refunding order -> 403")

    # Manager refunds order
    refund_res = client.put(f"/api/orders/{order_id}", json={"status": "Refunded"}, headers=mgr_headers)
    assert refund_res.status_code == 200, f"Manager refund failed: {refund_res.text}"

    db = SessionLocal()
    prod_restored = db.query(Product).filter(Product.id == 1).first()
    assert prod_restored.stock_quantity == stock_before, f"Stock not restored! Expected {stock_before}, got {prod_restored.stock_quantity}"
    db.close()
    print(f"[PASS] Manager refunded order: Stock restored to {stock_before}")

    # 5. Inventory KPIs & List
    inv_res = client.get("/api/inventory/kpis", headers=admin_headers)
    assert inv_res.status_code == 200
    print("[PASS] Inventory KPIs:", len(inv_res.json()), "cards")

    # 6. Promotions: Manager creates promo
    promo_payload = {
        "name": "[Test] FastApi Promo",
        "discount_type": "PERCENT",
        "discount_value": 15,
        "start_date": "2026-11-01T00:00:00Z",
        "end_date": "2026-12-31T23:59:59Z",
        "min_order_value": 100000,
        "product_ids": [1, 2]
    }
    p_res = client.post("/api/promotions", json=promo_payload, headers=mgr_headers)
    assert p_res.status_code == 201
    test_promo_id = p_res.json()["id"]
    print(f"[PASS] Manager created promotion #{test_promo_id}")

    # Staff blocked from deleting promo
    assert client.delete(f"/api/promotions/{test_promo_id}", headers=staff_headers).status_code == 403
    # Manager deletes promo
    assert client.delete(f"/api/promotions/{test_promo_id}", headers=mgr_headers).status_code == 200
    print(f"[PASS] Manager deleted promotion #{test_promo_id}")

    # 7. AI Recommendations
    recs_res = client.get("/api/recommendations", headers=admin_headers)
    assert recs_res.status_code == 200
    print(f"[PASS] Recommendations loaded: {len(recs_res.json())} items")

    # 8. Activity logs
    act_res = client.get("/api/activity-logs", headers=admin_headers)
    assert act_res.status_code == 200
    print(f"[PASS] Activity logs retrieved: total = {act_res.json()['total']}")

    # Clean up test records
    db = SessionLocal()
    # Delete test order items and order
    db.query(OrderDetail).filter(OrderDetail.order_id == order_id).delete()
    db.query(InventoryTransaction).filter(InventoryTransaction.reference_id == order_id).delete()
    db.query(Order).filter(Order.id == order_id).delete()
    # Delete test customer
    db.query(Customer).filter(Customer.id == new_cust_id).delete()
    db.commit()
    db.close()
    print("[PASS] Test data cleaned up cleanly")

    print("\n=======================================================")
    print(">>> 100% OF ALL FASTAPI BACKEND TESTS PASSED CLEANLY! <<<")
    print("=======================================================")

if __name__ == "__main__":
    run_tests()
