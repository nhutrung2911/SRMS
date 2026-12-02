from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Workspace, User, Product, Customer, CustomerSegment, Order, OrderDetail, RevokedToken

client = TestClient(app)

def run_security_tests():
    print("=== SRMS Security Penetration & Hardening Audit Suite ===")

    # 1. OWASP HTTP Security Headers
    root_res = client.get("/")
    assert root_res.headers.get("x-content-type-options") == "nosniff"
    assert root_res.headers.get("x-frame-options") == "DENY"
    assert "strict-origin" in (root_res.headers.get("referrer-policy") or "")
    print("[PASS] 1. OWASP Security Headers verified (X-Frame-Options, nosniff, Referrer-Policy)")

    # 2. JWT Revocation on Logout (Replay Attack Defense)
    login_res = client.post("/api/login", json={"email": "admin@srms.com", "password": "password"})
    assert login_res.status_code == 200
    tok = login_res.json()["token"]
    h = {"Authorization": f"Bearer {tok}"}

    assert client.get("/api/user", headers=h).status_code == 200
    assert client.post("/api/logout", headers=h).status_code == 200
    replay = client.get("/api/user", headers=h)
    assert replay.status_code == 401, f"Stolen/logged-out JWT should be rejected with 401, got {replay.status_code}"
    print("[PASS] 2. JWT Replay Attack blocked after Logout (jti revocation -> 401)")

    # Re-login as Admin for remaining tests
    admin_tok = client.post("/api/login", json={"email": "admin@srms.com", "password": "password"}).json()["token"]
    admin_h = {"Authorization": f"Bearer {admin_tok}"}

    # 3. Cross-Tenant IDOR Attack Defense
    evil_reg = client.post("/api/register", json={
        "store_name": "[SecTest] Attacker Shop",
        "name": "Attacker",
        "email": "attacker_sec@evil.vn",
        "password": "password123",
        "seed_sample_data": False,
    })
    assert evil_reg.status_code == 201
    evil_ws = evil_reg.json()["user"]["workspace_id"]
    evil_h = {"Authorization": f"Bearer {evil_reg.json()['token']}"}

    assert client.put("/api/users/1", json={"status": "Inactive"}, headers=evil_h).status_code == 404
    assert client.get("/api/customers/1", headers=evil_h).status_code == 404
    assert client.get("/api/products/1", headers=evil_h).status_code == 404
    assert client.delete("/api/products/1", headers=evil_h).status_code == 404
    assert client.get("/api/orders/1", headers=evil_h).status_code == 404
    print("[PASS] 3. Cross-Tenant IDOR attacks blocked across Users, Customers, Products & Orders (all -> 404)")

    # 4. Negative Quantity Tampering Attack
    neg_ord = client.post("/api/orders", json={
        "customer_id": 1,
        "payment_method": "Cash",
        "items": [{"product_id": 1, "quantity": -5}],
    }, headers=admin_h)
    assert neg_ord.status_code == 422, f"Expected 422 on negative quantity, got {neg_ord.status_code}"
    print("[PASS] 4. Negative quantity order tampering rejected -> 422")

    # 5. API Secret Masking in Settings
    orig_s = client.get("/api/settings", headers=admin_h).json()["settings"]
    client.put("/api/settings", json={"integrations": {"geminiApiKey": "AIzaSyTestSecretKey9988"}}, headers=admin_h)
    masked_s = client.get("/api/settings", headers=admin_h).json()["settings"]["integrations"]["geminiApiKey"]
    assert "AIzaSyTest" not in masked_s and masked_s.endswith("9988")
    # Restore blank
    client.put("/api/settings", json={"integrations": {"geminiApiKey": ""}}, headers=admin_h)
    print(f"[PASS] 5. API Secret masking verified (returned '{masked_s}', plaintext never exposed)")

    # 6. Oversized File Upload DoS Defense (> 5 MB)
    big_blob = b"0" * (5 * 1024 * 1024 + 1024)
    dos_res = client.post(
        "/api/imports/preview",
        data={"channel": "shopee"},
        files={"file": ("bomb.xlsx", big_blob, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=admin_h,
    )
    assert dos_res.status_code == 413, f"Expected 413 Payload Too Large, got {dos_res.status_code}"
    print("[PASS] 6. Oversized file upload DoS blocked -> 413 Payload Too Large")

    # 7. Brute-Force Login Rate Limiting (20 req/min per IP)
    attacker_ip_h = {"X-Forwarded-For": "203.0.113.99"}
    got_429 = False
    for _ in range(25):
        r = client.post("/api/login", json={"email": "admin@srms.com", "password": "wrong"}, headers=attacker_ip_h)
        if r.status_code == 429:
            got_429 = True
            assert "retry-after" in r.headers
            break
    assert got_429, "Rate limiter did not trigger 429 on brute-force login!"
    print("[PASS] 7. Brute-force login Rate Limiter triggered -> 429 Too Many Requests + Retry-After")

    # Cleanup
    db = SessionLocal()
    db.query(User).filter(User.workspace_id == evil_ws).delete(synchronize_session=False)
    db.query(Workspace).filter(Workspace.id == evil_ws).delete(synchronize_session=False)
    db.query(RevokedToken).delete(synchronize_session=False)
    db.commit()
    db.close()
    print("[PASS] 8. Temporary security test artifacts cleaned up")

    print("\n======================================================================")
    print(">>> ALL 7 OWASP SECURITY HARDENING CHECKS PASSED 100% FLAWLESSLY! <<<")
    print("======================================================================")

if __name__ == "__main__":
    run_security_tests()
