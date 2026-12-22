import json
from collections import deque
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

import pytest

from app.config import validate_runtime_config, _DEV_FALLBACK_SECRET
from app.database import SessionLocal
from app.models import (
    Product, Order, OrderDetail, InventoryTransaction, RevenueDaily,
    ActivityLog, SystemSetting, Promotion, Recommendation,
)
from app.security import RateLimitMiddleware
from app.tenant import (
    TenantContextMissingError,
    TenantIsolationViolationError,
    tenant_context,
    reset_tenant_context,
)


# =============================================================================
# 1. CENTRAL TENANT GUARD (FAIL-CLOSED + AUTO-ASSIGN + CROSS-TENANT BLOCK)
# =============================================================================
def test_central_guard_rejects_unscoped_query(two_workspaces):
    reset_tenant_context()
    db = SessionLocal()
    try:
        with pytest.raises(TenantContextMissingError):
            db.query(Product).all()
    finally:
        db.close()


def test_central_guard_auto_assigns_workspace_on_insert_and_blocks_cross_tenant(two_workspaces):
    ws_a = two_workspaces["A"]["workspace_id"]
    ws_b = two_workspaces["B"]["workspace_id"]
    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            p = Product(
                category_id=two_workspaces["category_id"],
                name="AutoAssigned Product",
                sku="AUTO-001",
                cost_price=10_000,
                base_price=20_000,
                current_price=20_000,
                stock_quantity=5,
                reorder_level=1,
                status="Active",
            )
            db.add(p)
            db.flush()
            assert p.workspace_id == ws_a
            db.rollback()

            bad_p = Product(
                workspace_id=ws_b,
                category_id=two_workspaces["category_id"],
                name="CrossTenant Inject",
                sku="BAD-001",
                cost_price=10_000,
                base_price=20_000,
                current_price=20_000,
                stock_quantity=5,
                reorder_level=1,
                status="Active",
            )
            db.add(bad_p)
            with pytest.raises(TenantIsolationViolationError):
                db.flush()
            db.rollback()
    finally:
        db.close()


# =============================================================================
# 2. EVERY GET ENDPOINT: WORKSPACE B DATA NEVER APPEARS IN WORKSPACE A RESPONSE
# =============================================================================
GET_ENDPOINTS = [
    "/api/dashboard/kpis",
    "/api/dashboard/chart",
    "/api/analytics/revenue",
    "/api/analytics/products",
    "/api/analytics/customers",
    "/api/forecast",
    "/api/insights",
    "/api/products",
    "/api/suppliers",
    "/api/inventory/kpis",
    "/api/inventory",
    "/api/orders",
    "/api/reference/customers",
    "/api/reference/promotions",
    "/api/promotions/kpis",
    "/api/promotions",
    "/api/recommendations",
    "/api/activity-logs",
    "/api/notifications",
    "/api/search?q=BETA",
    "/api/imports/history",
    "/api/users",
    "/api/settings",
    "/api/settings/vietqr-config",
]


@pytest.mark.parametrize("endpoint", GET_ENDPOINTS)
def test_every_get_endpoint_isolates_workspace_b(client, two_workspaces, endpoint):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    resp = client.get(endpoint, headers=headers_a)
    assert resp.status_code == 200, f"{endpoint} failed: {resp.status_code} {resp.text}"
    body_text = json.dumps(resp.json(), ensure_ascii=False)
    assert "BETA" not in body_text, f"Cross-tenant leak detected on {endpoint}: {body_text[:400]}"
    assert "beta_" not in body_text.lower(), f"Cross-tenant leak detected on {endpoint}: {body_text[:400]}"
    assert "9999000" not in body_text and "9999000.0" not in body_text, f"Workspace B revenue leaked on {endpoint}"


def test_get_by_id_cross_tenant_returns_404(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    b = two_workspaces["B"]

    for url in [
        f"/api/products/{b['product_id']}",
        f"/api/orders/{b['completed_order_id']}",
        f"/api/customers/{b['customer_id']}",
        f"/api/promotions/{b['promo_id']}",
    ]:
        r = client.get(url, headers=headers_a)
        assert r.status_code == 404, f"Expected 404 for {url}, got {r.status_code}: {r.text}"


# =============================================================================
# 3. EVERY WRITE / UPDATE / DELETE BY ID ACROSS TENANTS MUST RETURN 404
# =============================================================================
def test_write_update_delete_cross_tenant_returns_404(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    a = two_workspaces["A"]
    b = two_workspaces["B"]

    # PUT & DELETE Product
    assert client.put(f"/api/products/{b['product_id']}", json={"name": "Hacked"}, headers=headers_a).status_code == 404
    assert client.delete(f"/api/products/{b['product_id']}", headers=headers_a).status_code == 404

    # POST Inventory Adjust
    assert client.post(
        f"/api/inventory/{b['product_id']}/adjust",
        json={"type": "IN", "quantity": 5, "note": "hack"},
        headers=headers_a,
    ).status_code == 404

    # PUT Order (status change on B's order)
    assert client.put(
        f"/api/orders/{b['pending_order_id']}",
        json={"status": "Cancelled"},
        headers=headers_a,
    ).status_code == 404

    # POST Order using B's customer_id
    assert client.post(
        "/api/orders",
        json={
            "customer_id": b["customer_id"],
            "payment_method": "Cash",
            "items": [{"product_id": a["product_id"], "quantity": 1}],
        },
        headers=headers_a,
    ).status_code == 404

    # POST Order using B's product_id
    assert client.post(
        "/api/orders",
        json={
            "customer_id": a["customer_id"],
            "payment_method": "Cash",
            "items": [{"product_id": b["product_id"], "quantity": 1}],
        },
        headers=headers_a,
    ).status_code == 404

    # POST Order using B's promotion_id
    assert client.post(
        "/api/orders",
        json={
            "customer_id": a["customer_id"],
            "payment_method": "Cash",
            "items": [{"product_id": a["product_id"], "quantity": 1, "promotion_id": b["promo_id"]}],
        },
        headers=headers_a,
    ).status_code == 404

    # PUT Customer
    assert client.put(f"/api/customers/{b['customer_id']}", json={"name": "Hacked"}, headers=headers_a).status_code == 404

    # PUT & DELETE Promotion
    assert client.put(f"/api/promotions/{b['promo_id']}", json={"name": "Hacked"}, headers=headers_a).status_code == 404
    assert client.delete(f"/api/promotions/{b['promo_id']}", headers=headers_a).status_code == 404

    # POST Promotion referencing B's product_id
    assert client.post(
        "/api/promotions",
        json={
            "name": "Cross Promo",
            "discount_type": "PERCENT",
            "discount_value": 10,
            "start_date": datetime.utcnow().isoformat(),
            "end_date": (datetime.utcnow() + timedelta(days=5)).isoformat(),
            "product_ids": [b["product_id"]],
        },
        headers=headers_a,
    ).status_code == 404

    # POST Recommendation apply & dismiss
    assert client.post(f"/api/recommendations/{b['rec_id']}/apply", json={}, headers=headers_a).status_code == 404
    assert client.post(f"/api/recommendations/{b['rec_id']}/dismiss", json={}, headers=headers_a).status_code == 404

    # PUT Notification mark read
    assert client.put(f"/api/notifications/{b['notif_id']}/read", headers=headers_a).status_code == 404

    # PUT User update
    assert client.put(
        f"/api/users/{b['users']['admin']}",
        json={"name": "Hacked Admin", "status": "Inactive"},
        headers=headers_a,
    ).status_code == 404


# =============================================================================
# 4. SETTINGS & COPILOT ISOLATION + SECURITY
# =============================================================================
def test_settings_never_returns_secrets_and_logs_activity(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    headers_b = two_workspaces["B"]["headers"]["admin"]

    get_a = client.get("/api/settings", headers=headers_a)
    assert get_a.status_code == 200
    body_a = get_a.json()
    assert body_a["settings"]["general"]["companyName"] == "ALPHA_Company_Name"
    assert body_a["settings"]["integrations"]["geminiApiKeyConfigured"] is True
    assert body_a["settings"]["integrations"]["telegramBotTokenConfigured"] is True
    assert "geminiApiKey" not in body_a["settings"]["integrations"]
    assert "telegramBotToken" not in body_a["settings"]["integrations"]
    assert "AIza-" not in json.dumps(body_a)
    assert "TELEGRAM-SECRET" not in json.dumps(body_a)

    # Update Workspace A settings -> must not affect B, must not echo secrets, must log to ActivityLog
    put_a = client.put(
        "/api/settings",
        json={
            "general": {"companyName": "ALPHA_Updated_Corp"},
            "integrations": {"geminiApiKey": "AIza-ALPHA-NEW-SECRET"},
        },
        headers=headers_a,
    )
    assert put_a.status_code == 200
    put_body = put_a.json()
    assert "AIza-ALPHA-NEW-SECRET" not in json.dumps(put_body)
    assert put_body["settings"]["integrations"]["geminiApiKeyConfigured"] is True

    # Workspace B settings untouched
    get_b = client.get("/api/settings", headers=headers_b)
    assert get_b.status_code == 200
    assert get_b.json()["settings"]["general"]["companyName"] == "BETA_Company_Name"

    # ActivityLog recorded in Workspace A
    logs_a = client.get("/api/activity-logs?action=settings.updated", headers=headers_a).json()["data"]
    assert len(logs_a) >= 1
    assert logs_a[0]["subject_type"] == "settings"
    # Not visible in Workspace B
    logs_b = client.get("/api/activity-logs?action=settings.updated", headers=headers_b).json()["data"]
    assert len(logs_b) == 0


def test_copilot_uses_workspace_key_via_header_and_isolated_context(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    captured = {}

    class FakeResp:
        status_code = 200
        def json(self):
            return {"candidates": [{"content": {"parts": [{"text": "Alpha insights reply"}]}}]}

    class FakeHttpxClient:
        def __init__(self, *args, **kwargs):
            pass
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc, tb):
            return False
        def post(self, url, headers=None, json=None, **kwargs):
            captured["url"] = url
            captured["headers"] = headers or {}
            captured["json"] = json
            return FakeResp()

    with patch("app.services.copilot_service.httpx.Client", FakeHttpxClient):
        resp = client.post(
            "/api/copilot/chat",
            json={"message": "Tóm tắt doanh thu cửa hàng"},
            headers=headers_a,
        )

    assert resp.status_code == 200
    assert resp.json()["mode"] == "gemini"
    assert "?key=" not in captured["url"], "API key MUST NOT be passed in URL query string!"
    assert captured["headers"].get("x-goog-api-key") == "AIza-ALPHA-SECRET-KEY-123456"

    prompt_str = json.dumps(captured["json"], ensure_ascii=False)
    assert "ALPHA_Flagship_Product" in prompt_str
    assert "BETA" not in prompt_str
    assert "9,999,000" not in prompt_str


# =============================================================================
# 5. SECURITY HARDENING: PRODUCTION SECRET_KEY, TRUSTED PROXY IP, BUCKET CLEANUP
# =============================================================================
def test_production_missing_or_weak_secret_key_fails_fast():
    with pytest.raises(RuntimeError):
        validate_runtime_config("production", "")
    with pytest.raises(RuntimeError):
        validate_runtime_config("production", _DEV_FALLBACK_SECRET)
    with pytest.raises(RuntimeError):
        validate_runtime_config("production", "short-key")
    # Strong key passes
    validate_runtime_config("production", "A" * 40)


def test_client_ip_trusted_proxy_hops_and_bucket_cleanup():
    mw = RateLimitMiddleware(app=MagicMock())

    def _req(peer_ip: str, xff: str = ""):
        headers = {"x-forwarded-for": xff} if xff else {}
        return SimpleNamespace(headers=headers, client=SimpleNamespace(host=peer_ip))

    # Default TRUSTED_PROXY_HOPS=0 -> ignore spoofed X-Forwarded-For
    with patch("app.security.settings.TRUSTED_PROXY_HOPS", 0), patch("app.security.settings.TRUSTED_PROXIES_RAW", ""):
        assert mw._client_ip(_req("203.0.113.9", "1.2.3.4, 5.6.7.8")) == "203.0.113.9"

    # TRUSTED_PROXY_HOPS=1 -> pick rightmost untrusted hop (client IP before 1 reverse proxy)
    with patch("app.security.settings.TRUSTED_PROXY_HOPS", 1), patch("app.security.settings.TRUSTED_PROXIES_RAW", ""):
        assert mw._client_ip(_req("10.0.0.1", "spoofed.1.1.1, 198.51.100.42")) == "198.51.100.42"

    # Bucket cleanup removes expired entries
    mw._buckets["1.1.1.1:api"] = deque([100.0, 105.0])
    mw._buckets["2.2.2.2:api"] = deque([195.0])
    removed = mw.cleanup_stale_buckets(now=200.0)
    assert removed == 1
    assert "1.1.1.1:api" not in mw._buckets
    assert "2.2.2.2:api" in mw._buckets


# =============================================================================
# 6. PORTED PHPUNIT BUSINESS LOGIC TESTS
# =============================================================================
def test_order_completion_deducts_stock_and_updates_revenue_daily(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    a = two_workspaces["A"]

    # Create Pending order for 4 units of product_id (initial stock = 50)
    create_resp = client.post(
        "/api/orders",
        json={
            "customer_id": a["customer_id"],
            "payment_method": "Cash",
            "items": [{"product_id": a["product_id"], "quantity": 4}],
        },
        headers=headers_a,
    )
    assert create_resp.status_code == 201
    order_id = create_resp.json()["id"]

    # Complete order
    comp_resp = client.put(f"/api/orders/{order_id}", json={"status": "Completed"}, headers=headers_a)
    assert comp_resp.status_code == 200

    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            prod = db.query(Product).filter(Product.id == a["product_id"]).first()
            assert prod.stock_quantity == 46

            tx = db.query(InventoryTransaction).filter(
                InventoryTransaction.product_id == a["product_id"],
                InventoryTransaction.type == "OUT",
                InventoryTransaction.reference_id == order_id,
            ).first()
            assert tx is not None
            assert tx.quantity == 4

            today_rev = db.query(RevenueDaily).filter(RevenueDaily.date == datetime.utcnow().date()).first()
            assert today_rev is not None
            assert float(today_rev.total_revenue) == 1_000_000.0
            assert int(today_rev.total_orders) == 1
    finally:
        db.close()


def test_order_completion_insufficient_stock_rolls_back_atomically(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    a = two_workspaces["A"]

    # Order has item 1 (2 units of p1, stock=50 -> ok) and item 2 (10 units of p2, stock=3 -> FAIL!)
    create_resp = client.post(
        "/api/orders",
        json={
            "customer_id": a["customer_id"],
            "payment_method": "Cash",
            "items": [
                {"product_id": a["product_id"], "quantity": 2},
                {"product_id": a["low_stock_product_id"], "quantity": 10},
            ],
        },
        headers=headers_a,
    )
    assert create_resp.status_code == 201
    order_id = create_resp.json()["id"]

    comp_resp = client.put(f"/api/orders/{order_id}", json={"status": "Completed"}, headers=headers_a)
    assert comp_resp.status_code == 422

    # Verify full atomic rollback: p1 stock MUST still be 50, p2 still 3, order still Pending
    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            p1 = db.query(Product).filter(Product.id == a["product_id"]).first()
            p2 = db.query(Product).filter(Product.id == a["low_stock_product_id"]).first()
            ord_obj = db.query(Order).filter(Order.id == order_id).first()
            assert p1.stock_quantity == 50
            assert p2.stock_quantity == 3
            assert ord_obj.status == "Pending"
    finally:
        db.close()


def test_refund_past_date_order_reverses_past_revenue_daily_and_restores_stock(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    ws_b = two_workspaces["B"]["workspace_id"]
    a = two_workspaces["A"]
    past_day = a["past_day"]

    # Refund the seeded Completed order from past_day (2 units of p1, revenue=500_000, profit=300_000)
    resp = client.put(
        f"/api/orders/{a['completed_order_id']}",
        json={"status": "Refunded"},
        headers=headers_a,
    )
    assert resp.status_code == 200

    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            p1 = db.query(Product).filter(Product.id == a["product_id"]).first()
            assert p1.stock_quantity == 52  # 50 + 2 restored

            rev_past = db.query(RevenueDaily).filter(RevenueDaily.date == past_day).first()
            assert rev_past is not None
            assert float(rev_past.total_revenue) == 0.0
            assert float(rev_past.total_profit) == 0.0
            assert int(rev_past.total_orders) == 0

            # Today should NOT be touched
            rev_today = db.query(RevenueDaily).filter(RevenueDaily.date == datetime.utcnow().date()).first()
            assert rev_today is None

        # Workspace B's past_day RevenueDaily MUST be completely untouched
        with tenant_context(ws_b):
            rev_b = db.query(RevenueDaily).filter(RevenueDaily.date == past_day).first()
            assert float(rev_b.total_revenue) == 9_999_000.0
            assert int(rev_b.total_orders) == 1
    finally:
        db.close()


def test_five_role_rbac_matrix(client, two_workspaces):
    h = two_workspaces["A"]["headers"]
    a = two_workspaces["A"]

    # (method, url, payload, allowed_roles, forbidden_roles) matching PermissionService.MATRIX
    cases = [
        ("GET", "/api/dashboard/kpis", None, ["admin", "director", "manager"], ["staff", "customer_service"]),
        ("GET", "/api/analytics/revenue", None, ["admin", "director", "manager"], ["staff", "customer_service"]),
        ("GET", "/api/analytics/customers", None, ["admin", "director", "manager", "customer_service"], ["staff"]),
        ("GET", "/api/activity-logs", None, ["admin", "director"], ["manager", "staff", "customer_service"]),
        ("GET", "/api/users", None, ["admin"], ["director", "manager", "staff", "customer_service"]),
        ("GET", "/api/settings", None, ["admin"], ["director", "manager", "staff", "customer_service"]),
        (
            "POST",
            f"/api/inventory/{a['product_id']}/adjust",
            {"type": "IN", "quantity": 1, "note": "rbac check"},
            ["admin", "manager"],
            ["director", "staff", "customer_service"],
        ),
        (
            "POST",
            "/api/customers",
            {"name": "RBAC Cust", "phone": "0912345678"},
            ["admin", "staff"],
            ["director", "manager", "customer_service"],
        ),
        (
            "PUT",
            f"/api/customers/{a['customer_id']}",
            {"name": "RBAC Updated Cust"},
            ["admin", "customer_service"],
            ["director", "manager", "staff"],
        ),
        (
            "POST",
            "/api/promotions",
            {
                "name": "RBAC Promo",
                "discount_type": "PERCENT",
                "discount_value": 5,
                "start_date": datetime.utcnow().isoformat(),
                "end_date": (datetime.utcnow() + timedelta(days=3)).isoformat(),
            },
            ["admin", "manager"],
            ["director", "staff", "customer_service"],
        ),
        (
            "PUT",
            f"/api/orders/{a['completed_order_id']}",
            {"status": "Refunded"},
            [],
            ["director", "staff", "customer_service"],
        ),
    ]

    for method, url, payload, allowed, forbidden in cases:
        for role in forbidden:
            r = client.request(method, url, json=payload, headers=h[role])
            assert r.status_code == 403, f"Role {role} should be 403 on {method} {url}, got {r.status_code}"
        for role in allowed:
            r = client.request(method, url, json=payload, headers=h[role])
            assert r.status_code in (200, 201), f"Role {role} should succeed on {method} {url}, got {r.status_code}: {r.text}"


def test_activity_logs_for_cancel_refund_promotion_recommendation(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    a = two_workspaces["A"]

    # 1. Cancel pending order
    assert client.put(f"/api/orders/{a['pending_order_id']}", json={"status": "Cancelled"}, headers=headers_a).status_code == 200

    # 2. Refund completed order
    assert client.put(f"/api/orders/{a['completed_order_id']}", json={"status": "Refunded"}, headers=headers_a).status_code == 200

    # 3. Create promotion
    p_resp = client.post(
        "/api/promotions",
        json={
            "name": "Audit Trail Promo",
            "discount_type": "FIXED",
            "discount_value": 20_000,
            "start_date": datetime.utcnow().isoformat(),
            "end_date": (datetime.utcnow() + timedelta(days=7)).isoformat(),
        },
        headers=headers_a,
    )
    assert p_resp.status_code == 201

    # 4. Dismiss recommendation (and create a 2nd rec to apply)
    assert client.post(f"/api/recommendations/{a['rec_id']}/dismiss", json={"notes": "later"}, headers=headers_a).status_code == 200

    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            rec2 = Recommendation(
                workspace_id=ws_a,
                type="Pricing",
                target_type="product",
                target_id=a["product_id"],
                reason="High demand",
                recommended_action="Increase price to 260,000",
                action_payload={"action": "update_price", "new_price": 260000},
                status="Pending",
                generated_at=datetime.utcnow(),
            )
            db.add(rec2)
            db.commit()
            rec2_id = rec2.id
    finally:
        db.close()

    assert client.post(f"/api/recommendations/{rec2_id}/apply", json={}, headers=headers_a).status_code == 200

    logs = client.get("/api/activity-logs?per_page=50", headers=headers_a).json()["data"]
    actions = {item["action"] for item in logs}
    for expected in [
        "order.cancelled",
        "order.refunded",
        "promotion.created",
        "recommendation.dismissed",
        "recommendation.applied",
    ]:
        assert expected in actions, f"Missing expected activity log action: {expected} (found: {actions})"
