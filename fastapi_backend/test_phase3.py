from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import (
    Workspace, User, Product, Customer, CustomerSegment, Order, OrderDetail
)

client = TestClient(app)

def run_phase3_tests():
    print("=== Testing SRMS Phase 3 (Multi-Tenant SaaS, AI Business Copilot, VietQR) ===")

    # 1. Self-Service Multi-Tenant Workspace Registration
    reg_res = client.post("/api/register", json={
        "store_name": "[Test] Boutique SaaS Shop",
        "name": "Boutique Owner",
        "email": "owner_phase3@boutique.vn",
        "password": "password123",
        "seed_sample_data": True,
    })
    assert reg_res.status_code == 201, reg_res.text
    ws_id = reg_res.json()["user"]["workspace_id"]
    ws_token = reg_res.json()["token"]
    ws_headers = {"Authorization": f"Bearer {ws_token}"}
    assert ws_id > 1
    print(f"[PASS] 1. Self-service SaaS Sign-Up created Workspace #{ws_id} with starter data")

    # 2. Multi-Tenant User Isolation Check
    ws_users = client.get("/api/users", headers=ws_headers).json()["users"]
    assert len(ws_users) == 1 and ws_users[0]["email"] == "owner_phase3@boutique.vn"
    print("[PASS] 2. Multi-tenant isolation verified (New workspace sees only its own users)")

    # 3. 1-Click Demo Sandbox Login
    demo_admin = client.post("/api/demo-login", json={"role": "admin"})
    demo_staff = client.post("/api/demo-login", json={"role": "staff"})
    assert demo_admin.status_code == 200 and demo_admin.json()["user"]["role"] == "admin"
    assert demo_staff.status_code == 200 and demo_staff.json()["user"]["role"] == "staff"
    admin_h = {"Authorization": f"Bearer {demo_admin.json()['token']}"}
    staff_h = {"Authorization": f"Bearer {demo_staff.json()['token']}"}
    print("[PASS] 3. 1-Click Demo Sandbox Login verified for Admin & Staff")

    # 4. AI Business Copilot (RBAC + Live Vietnamese Analytics)
    assert client.post("/api/copilot/chat", json={"message": "Doanh thu"}, headers=staff_h).status_code == 403
    cp1 = client.post("/api/copilot/chat", json={"message": "Phí sàn và đơn lỗ ngầm hiện tại thế nào?"}, headers=admin_h)
    assert cp1.status_code == 200, cp1.text
    assert "Lợi nhuận ròng" in cp1.json()["reply"]
    cp2 = client.post("/api/copilot/chat", json={"message": "Tệp khách hàng VIP RFM ra sao?"}, headers=admin_h)
    assert cp2.status_code == 200 and "RFM" in cp2.json()["reply"]
    print(f"[PASS] 4. AI Business Copilot verified (mode={cp1.json()['mode']}, Staff blocked -> 403)")

    # 5. VietQR Config Access Control (Staff can view QR config, blocked from Admin secret settings)
    qr_res = client.get("/api/settings/vietqr-config", headers=staff_h)
    assert qr_res.status_code == 200 and "bankBin" in qr_res.json()
    assert client.get("/api/settings", headers=staff_h).status_code == 403
    print("[PASS] 5. VietQR public bank config accessible for checkout; secret keys Admin-only")

    # 6. Clean up temporary Workspace #ws_id and its starter records
    db = SessionLocal()
    oids = [o.id for o in db.query(Order).filter(Order.workspace_id == ws_id).all()]
    cids = [c.id for c in db.query(Customer).filter(Customer.workspace_id == ws_id).all()]
    if oids:
        db.query(OrderDetail).filter(OrderDetail.order_id.in_(oids)).delete(synchronize_session=False)
        db.query(Order).filter(Order.id.in_(oids)).delete(synchronize_session=False)
    if cids:
        db.query(CustomerSegment).filter(CustomerSegment.customer_id.in_(cids)).delete(synchronize_session=False)
        db.query(Customer).filter(Customer.id.in_(cids)).delete(synchronize_session=False)
    db.query(Product).filter(Product.workspace_id == ws_id).delete(synchronize_session=False)
    db.query(User).filter(User.workspace_id == ws_id).delete(synchronize_session=False)
    db.query(Workspace).filter(Workspace.id == ws_id).delete(synchronize_session=False)
    db.commit()
    db.close()
    print("[PASS] 6. Temporary Phase 3 SaaS test workspace cleaned up cleanly")

    print("\n==================================================================")
    print(">>> ALL 6 PHASE 3 SAAS, AI COPILOT & VIETQR TESTS PASSED 100%! <<<")
    print("==================================================================")

if __name__ == "__main__":
    run_phase3_tests()
