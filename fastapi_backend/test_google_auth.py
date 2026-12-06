"""
Automated verification tests for Google OAuth (Gmail) Sign-Up & Sign-In API.
Mocks Google's tokeninfo endpoint so tests run offline with zero real secrets.
"""
import os
import sys
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import app
from app.config import settings
from app.database import SessionLocal
from app.models import (
    Workspace,
    User,
    Product,
    Customer,
    CustomerSegment,
    Order,
    OrderDetail,
    ActivityLog,
)

TEST_CLIENT_ID = "test-google-client-id-12345.apps.googleusercontent.com"
TEST_EMAIL = "gmail.test.owner@gmail.com"
TEST_SUB = "google-sub-999999999999"


def _mock_tokeninfo_response(payload: dict, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    return resp


def _cleanup_test_data():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == TEST_EMAIL).first()
        ws_id = user.workspace_id if user else None

        if ws_id:
            orders = db.query(Order).filter(Order.workspace_id == ws_id).all()
            order_ids = [o.id for o in orders]
            if order_ids:
                db.query(OrderDetail).filter(OrderDetail.order_id.in_(order_ids)).delete(synchronize_session=False)
                db.query(Order).filter(Order.id.in_(order_ids)).delete(synchronize_session=False)

            customers = db.query(Customer).filter(Customer.workspace_id == ws_id).all()
            cust_ids = [c.id for c in customers]
            if cust_ids:
                db.query(CustomerSegment).filter(CustomerSegment.customer_id.in_(cust_ids)).delete(synchronize_session=False)
                db.query(Customer).filter(Customer.id.in_(cust_ids)).delete(synchronize_session=False)

            db.query(Product).filter(Product.workspace_id == ws_id).delete(synchronize_session=False)

        if user:
            db.query(ActivityLog).filter(ActivityLog.user_id == user.id).delete(synchronize_session=False)
            db.delete(user)
            db.flush()

        if ws_id:
            ws = db.query(Workspace).filter(Workspace.id == ws_id).first()
            if ws:
                db.delete(ws)

        db.commit()
    finally:
        db.close()


def run_tests():
    _cleanup_test_data()
    orig_client_id = settings.GOOGLE_CLIENT_ID
    try:
        with TestClient(app) as client:
            # 1. Config endpoint when disabled
            settings.GOOGLE_CLIENT_ID = ""
            r_disabled = client.get("/api/auth/google/config")
            assert r_disabled.status_code == 200, r_disabled.text
            assert r_disabled.json() == {"enabled": False, "client_id": ""}
            print("[PASS] GET /api/auth/google/config (disabled)")

            # Enable Google Client ID for subsequent tests
            settings.GOOGLE_CLIENT_ID = TEST_CLIENT_ID
            r_enabled = client.get("/api/auth/google/config")
            assert r_enabled.status_code == 200, r_enabled.text
            assert r_enabled.json() == {"enabled": True, "client_id": TEST_CLIENT_ID}
            print("[PASS] GET /api/auth/google/config (enabled)")

            # 2. Reject wrong audience (aud mismatch)
            wrong_aud = _mock_tokeninfo_response({
                "aud": "evil-other-app.apps.googleusercontent.com",
                "sub": TEST_SUB,
                "email": TEST_EMAIL,
                "email_verified": "true",
                "name": "Test Owner",
            })
            with patch("app.routers.auth.httpx.Client.get", return_value=wrong_aud):
                r_bad_aud = client.post("/api/auth/google", json={"credential": "fake-jwt-token"})
                assert r_bad_aud.status_code == 401, f"Expected 401, got {r_bad_aud.status_code}: {r_bad_aud.text}"
            print("[PASS] Reject Google token with mismatched aud (401)")

            # 3. Reject unverified email
            unverified = _mock_tokeninfo_response({
                "aud": TEST_CLIENT_ID,
                "sub": TEST_SUB,
                "email": TEST_EMAIL,
                "email_verified": "false",
                "name": "Test Owner",
            })
            with patch("app.routers.auth.httpx.Client.get", return_value=unverified):
                r_unverified = client.post("/api/auth/google", json={"credential": "fake-jwt-token"})
                assert r_unverified.status_code == 401, f"Expected 401, got {r_unverified.status_code}: {r_unverified.text}"
            print("[PASS] Reject Google token with unverified email (401)")

            # 4. First-time Gmail Sign-Up -> creates isolated Workspace + Admin User + sample data
            valid_token = _mock_tokeninfo_response({
                "aud": TEST_CLIENT_ID,
                "sub": TEST_SUB,
                "email": TEST_EMAIL,
                "email_verified": "true",
                "name": "Minh Anh Gmail",
                "picture": "https://lh3.googleusercontent.com/a/test-avatar",
            })
            with patch("app.routers.auth.httpx.Client.get", return_value=valid_token):
                r_signup = client.post(
                    "/api/auth/google",
                    json={
                        "credential": "valid-google-id-token",
                        "store_name": "Gmail Boutique",
                        "seed_sample_data": True,
                    },
                )
                assert r_signup.status_code == 200, f"Signup failed: {r_signup.status_code} {r_signup.text}"
                data = r_signup.json()
                assert data["is_new_user"] is True
                assert data["token"]
                assert data["user"]["email"] == TEST_EMAIL
                assert data["user"]["role"] == "admin"
                assert data["user"]["workspace_name"] == "Gmail Boutique"
                assert data["user"]["avatar_url"] == "https://lh3.googleusercontent.com/a/test-avatar"
                first_ws_id = data["user"]["workspace_id"]
                first_user_id = data["user"]["id"]
                print(f"[PASS] First-time Gmail Sign-Up created Workspace #{first_ws_id} & User #{first_user_id}")

                # Verify JWT token works on protected endpoint /api/me
                r_me = client.get("/api/me", headers={"Authorization": f"Bearer {data['token']}"})
                assert r_me.status_code == 200, r_me.text
                me_data = r_me.json()
                assert (me_data.get("email") or me_data.get("user", {}).get("email")) == TEST_EMAIL
                print("[PASS] Issued JWT authenticates /api/me")

                # 5. Second Gmail Sign-In -> reuses existing user & workspace (is_new_user == False)
                r_signin = client.post(
                    "/api/auth/google",
                    json={"credential": "valid-google-id-token"},
                )
                assert r_signin.status_code == 200, r_signin.text
                data2 = r_signin.json()
                assert data2["is_new_user"] is False
                assert data2["user"]["id"] == first_user_id
                assert data2["user"]["workspace_id"] == first_ws_id
                print("[PASS] Returning Gmail Sign-In reuses existing account & workspace")

        print("\nALL GOOGLE OAUTH API TESTS PASSED!")
    finally:
        settings.GOOGLE_CLIENT_ID = orig_client_id
        _cleanup_test_data()
        print("[CLEANUP] Removed temporary Google test workspace and user.")


if __name__ == "__main__":
    run_tests()
