import ast
import io
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest

from app.database import SessionLocal
from app.models import (
    Brand, Category, Customer, CustomerSegment, Product, Order, RevenueDaily,
    ImportBatch, Recommendation,
)
from app.services.rfm_service import RfmService
from app.services.recommendation_engine import RecommendationEngine
from app.tenant import tenant_context


# =============================================================================
# TASK 2: STATIC AST CHECK — FORBID UNAPPROVED RAW SQL / CORE BULK WRITES
# =============================================================================
# Allowlist format: {(relative_posix_path, line_or_symbol): "justification"}
# Currently EMPTY: all routers and services use ORM Session queries guarded by app/tenant.py.
ALLOWED_RAW_OR_BULK_SQL: dict[tuple[str, str], str] = {}

FORBIDDEN_FUNC_NAMES = {"text", "insert", "update", "delete"}
FORBIDDEN_ATTR_NAMES = {"execute", "bulk_insert_mappings", "bulk_save_objects", "bulk_update_mappings"}


def test_static_no_unapproved_raw_sql_or_bulk_writes_in_routers_and_services():
    backend_app = Path(__file__).resolve().parents[1] / "app"
    scan_dirs = [backend_app / "routers", backend_app / "services"]
    violations: list[str] = []

    for directory in scan_dirs:
        for py_file in sorted(directory.glob("*.py")):
            rel = py_file.relative_to(backend_app).as_posix()
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))

            # Track SQLAlchemy Core imports so we don't flag Python dict.update() etc.
            sa_core_imported = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("sqlalchemy"):
                    for alias in node.names:
                        local_name = alias.asname or alias.name
                        if alias.name in FORBIDDEN_FUNC_NAMES:
                            sa_core_imported.add(local_name)

            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                symbol = None
                if isinstance(func, ast.Name) and func.id in sa_core_imported:
                    symbol = func.id
                elif isinstance(func, ast.Attribute) and func.attr in FORBIDDEN_ATTR_NAMES:
                    # Only flag db.execute / session.execute / bulk_* calls
                    if func.attr == "execute":
                        target_name = func.value.id if isinstance(func.value, ast.Name) else ""
                        if target_name in ("db", "session", "conn", "connection"):
                            symbol = f"{target_name}.execute"
                    else:
                        symbol = func.attr

                if symbol and (rel, symbol) not in ALLOWED_RAW_OR_BULK_SQL:
                    violations.append(f"{rel}:{node.lineno} uses disallowed '{symbol}()' without allowlist justification")

    assert not violations, "Unapproved raw SQL / bulk write detected:\n" + "\n".join(violations)


# =============================================================================
# TASK 3: IMPORTS ISOLATION (PREVIEW, COMMIT, HISTORY — SAME SKU & ORDER CODE)
# =============================================================================
def _build_csv_bytes(order_code: str, sku: str, product_name: str, qty: int, unit_price: float, order_date: str) -> bytes:
    csv_text = (
        "order_code,sku,product_name,quantity,unit_price,cost_price,platform_fee,order_date,status,customer_name,customer_phone\n"
        f"{order_code},{sku},{product_name},{qty},{unit_price},50000,10000,{order_date},Completed,Buyer {order_code},0988776655\n"
    )
    return csv_text.encode("utf-8")


def test_imports_preview_commit_history_isolated_with_same_sku_and_order_code(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    headers_b = two_workspaces["B"]["headers"]["admin"]
    ws_a = two_workspaces["A"]["workspace_id"]
    ws_b = two_workspaces["B"]["workspace_id"]

    shared_sku = "SHARED-SKU-777"
    shared_code = "SP-SAME-ORDER-999"
    imp_date = (datetime.utcnow() - timedelta(days=2)).strftime("%Y-%m-%d")

    csv_a = _build_csv_bytes(shared_code, shared_sku, "Alpha Imported Item", qty=2, unit_price=200_000, order_date=imp_date)
    csv_b = _build_csv_bytes(shared_code, shared_sku, "Beta Imported Item", qty=3, unit_price=300_000, order_date=imp_date)

    # 1. Preview for A
    prev_a = client.post(
        "/api/imports/preview",
        data={"channel": "shopee"},
        files={"file": ("alpha_orders.csv", io.BytesIO(csv_a), "text/csv")},
        headers=headers_a,
    )
    assert prev_a.status_code == 200, prev_a.text
    assert prev_a.json()["summary"]["skipped_duplicates"] == 0

    # 2. Commit for A
    comm_a = client.post(
        "/api/imports/commit",
        data={"channel": "shopee"},
        files={"file": ("alpha_orders.csv", io.BytesIO(csv_a), "text/csv")},
        headers=headers_a,
    )
    assert comm_a.status_code == 201, comm_a.text
    assert comm_a.json()["summary"]["new_orders"] == 1

    # 3. Preview & Commit for B with the EXACT SAME SKU and EXACT SAME external_order_code
    prev_b = client.post(
        "/api/imports/preview",
        data={"channel": "shopee"},
        files={"file": ("beta_secret_orders.csv", io.BytesIO(csv_b), "text/csv")},
        headers=headers_b,
    )
    assert prev_b.status_code == 200, prev_b.text
    assert prev_b.json()["summary"]["skipped_duplicates"] == 0, "Workspace B should NOT see Workspace A's external_order_code as duplicate!"

    comm_b = client.post(
        "/api/imports/commit",
        data={"channel": "shopee"},
        files={"file": ("beta_secret_orders.csv", io.BytesIO(csv_b), "text/csv")},
        headers=headers_b,
    )
    assert comm_b.status_code == 201, comm_b.text
    assert comm_b.json()["summary"]["new_orders"] == 1

    # 4. Verify RevenueDaily is recorded separately per workspace for imp_date
    target_day = datetime.strptime(imp_date, "%Y-%m-%d").date()
    db = SessionLocal()
    try:
        with tenant_context(ws_a):
            rd_a = db.query(RevenueDaily).filter(RevenueDaily.date == target_day).first()
            assert rd_a is not None
            assert float(rd_a.total_revenue) == 400_000.0
            assert int(rd_a.total_orders) == 1
            cat_a = db.query(Category).filter(Category.name == "Omnichannel").first()
            assert cat_a is not None and cat_a.workspace_id == ws_a

        with tenant_context(ws_b):
            rd_b = db.query(RevenueDaily).filter(RevenueDaily.date == target_day).first()
            assert rd_b is not None
            assert float(rd_b.total_revenue) == 900_000.0
            assert int(rd_b.total_orders) == 1
    finally:
        db.close()

    # 5. History isolation: A never sees B's batch, B never sees A's batch
    hist_a = client.get("/api/imports/history", headers=headers_a).json()
    hist_b = client.get("/api/imports/history", headers=headers_b).json()
    files_a = [h["filename"] for h in hist_a]
    files_b = [h["filename"] for h in hist_b]
    assert "alpha_orders.csv" in files_a
    assert "beta_secret_orders.csv" not in files_a
    assert "beta_secret_orders.csv" in files_b
    assert "alpha_orders.csv" not in files_b


# =============================================================================
# TASK 4: BACKGROUND JOBS (RFM & RECOMMENDATIONS) ITERATE PER-WORKSPACE
# =============================================================================
def test_background_jobs_rfm_and_recommendations_isolated_across_workspaces(two_workspaces):
    ws_a = two_workspaces["A"]["workspace_id"]
    ws_b = two_workspaces["B"]["workspace_id"]
    now = datetime.utcnow()

    db = SessionLocal()
    try:
        # Seed 6 customers in A with spending 100k..600k, and 6 customers in B with spending 1M..6M
        with tenant_context(ws_a):
            for i in range(1, 7):
                db.add(Customer(
                    workspace_id=ws_a,
                    name=f"ALPHA_RFM_{i}",
                    email=f"alpha_rfm_{i}@a.test",
                    total_spending=i * 100_000,
                    total_orders=i,
                    last_purchase_date=now - timedelta(days=i * 5),
                    created_at=now - timedelta(days=60),
                    updated_at=now,
                ))
        with tenant_context(ws_b):
            for i in range(1, 7):
                db.add(Customer(
                    workspace_id=ws_b,
                    name=f"BETA_RFM_{i}",
                    email=f"beta_rfm_{i}@b.test",
                    total_spending=i * 1_000_000,
                    total_orders=i * 2,
                    last_purchase_date=now - timedelta(days=i * 3),
                    created_at=now - timedelta(days=60),
                    updated_at=now,
                ))
        db.commit()

        # Run background jobs WITHOUT workspace_id -> must iterate each workspace in tenant_context
        rfm_res1 = RfmService.recalculate_all(db)
        assert rfm_res1["workspaces_processed"] >= 2
        rec_res1 = RecommendationEngine.generate_for_all(db)
        assert rec_res1["workspaces_processed"] >= 2

        with tenant_context(ws_a):
            snap_a_before = {
                s.customer_id: (s.r_score, s.f_score, s.m_score, s.segment_name, s.is_vip)
                for s in db.query(CustomerSegment).all()
            }

        # Dramatically mutate Workspace B's customer spending & recency
        with tenant_context(ws_b):
            for c in db.query(Customer).all():
                c.total_spending = float(c.total_spending or 0) * 100.0
                c.total_orders = int(c.total_orders or 0) + 500
                c.last_purchase_date = now - timedelta(days=300)
            db.commit()

        # Re-run background RFM job
        RfmService.recalculate_all(db)

        with tenant_context(ws_a):
            snap_a_after = {
                s.customer_id: (s.r_score, s.f_score, s.m_score, s.segment_name, s.is_vip)
                for s in db.query(CustomerSegment).all()
            }

        assert snap_a_after == snap_a_before, "Workspace A RFM segments MUST NOT change when Workspace B data changes!"
    finally:
        db.close()


# =============================================================================
# TASK 5: CATEGORY & BRAND (NULL = GLOBAL STANDARD, TENANT-PRIVATE ISOLATION)
# =============================================================================
def test_category_and_brand_global_vs_tenant_isolation(client, two_workspaces):
    headers_a = two_workspaces["A"]["headers"]["admin"]
    headers_b = two_workspaces["B"]["headers"]["admin"]
    global_cat_id = two_workspaces["category_id"]
    global_brand_id = two_workspaces["brand_id"]

    # 1. Both A and B see global standard category & brand
    assert any(c["id"] == global_cat_id and c["is_global"] is True for c in client.get("/api/categories", headers=headers_a).json())
    assert any(b["id"] == global_brand_id and b["is_global"] is True for b in client.get("/api/brands", headers=headers_b).json())

    # 2. A creates private brand & private category
    br_a = client.post("/api/brands", json={"name": "AlphaPrivateBrand"}, headers=headers_a)
    assert br_a.status_code == 201
    br_a_id = br_a.json()["id"]

    cat_a = client.post("/api/categories", json={"name": "AlphaPrivateCat"}, headers=headers_a)
    assert cat_a.status_code == 201
    cat_a_id = cat_a.json()["id"]

    # 3. A sees them; B MUST NOT see them
    brands_a = [b["name"] for b in client.get("/api/brands", headers=headers_a).json()]
    brands_b = [b["name"] for b in client.get("/api/brands", headers=headers_b).json()]
    cats_b = [c["name"] for c in client.get("/api/categories", headers=headers_b).json()]
    assert "AlphaPrivateBrand" in brands_a
    assert "AlphaPrivateBrand" not in brands_b
    assert "AlphaPrivateCat" not in cats_b

    # 4. B trying to edit/delete A's private brand/category -> 404
    assert client.put(f"/api/brands/{br_a_id}", json={"name": "Hijack"}, headers=headers_b).status_code == 404
    assert client.delete(f"/api/brands/{br_a_id}", headers=headers_b).status_code == 404
    assert client.put(f"/api/categories/{cat_a_id}", json={"name": "Hijack"}, headers=headers_b).status_code == 404
    assert client.delete(f"/api/categories/{cat_a_id}", headers=headers_b).status_code == 404

    # 5. A trying to edit/delete GLOBAL (NULL) brand/category -> 403
    assert client.put(f"/api/brands/{global_brand_id}", json={"name": "HackGlobal"}, headers=headers_a).status_code == 403
    assert client.delete(f"/api/brands/{global_brand_id}", headers=headers_a).status_code == 403
    assert client.put(f"/api/categories/{global_cat_id}", json={"name": "HackGlobal"}, headers=headers_a).status_code == 403
    assert client.delete(f"/api/categories/{global_cat_id}", headers=headers_a).status_code == 403

    # 6. A can edit & delete its own private brand & category
    assert client.put(f"/api/brands/{br_a_id}", json={"name": "AlphaRenamedBrand"}, headers=headers_a).status_code == 200
    assert client.delete(f"/api/brands/{br_a_id}", headers=headers_a).status_code == 200
    assert client.put(f"/api/categories/{cat_a_id}", json={"name": "AlphaRenamedCat"}, headers=headers_a).status_code == 200
    assert client.delete(f"/api/categories/{cat_a_id}", headers=headers_a).status_code == 200


# =============================================================================
# TASK 7: SPOOFED X-FORWARDED-FOR CANNOT BYPASS RATE LIMIT
# =============================================================================
def test_spoofed_x_forwarded_for_cannot_bypass_rate_limit(client, two_workspaces):
    # Case A: TRUSTED_PROXY_HOPS = 0 (direct connection, default)
    # Attacker rotates fake X-Forwarded-For on every request -> MUST still hit 429 on req #26
    with patch("app.security.settings.TRUSTED_PROXY_HOPS", 0), patch("app.security.settings.TRUSTED_PROXIES_RAW", ""):
        statuses = []
        for i in range(26):
            r = client.post(
                "/api/login",
                json={"email": "nobody@example.com", "password": "wrong"},
                headers={"X-Forwarded-For": f"10.0.0.{i + 1}"},
            )
            statuses.append(r.status_code)
        assert 429 in statuses, f"Spoofed X-Forwarded-For bypassed rate limit! Statuses: {statuses}"
        assert statuses[-1] == 429

    # Case B: TRUSTED_PROXY_HOPS = 1 (behind 1 trusted proxy like Render)
    # Attacker prepends rotating fake IPs while proxy appends real client IP 198.51.100.77 -> MUST hit 429
    with patch("app.security.settings.TRUSTED_PROXY_HOPS", 1), patch("app.security.settings.TRUSTED_PROXIES_RAW", ""):
        statuses_proxy = []
        for i in range(26):
            r = client.post(
                "/api/login",
                json={"email": "nobody@example.com", "password": "wrong"},
                headers={"X-Forwarded-For": f"1.2.3.{i + 1}, 198.51.100.77"},
            )
            statuses_proxy.append(r.status_code)
        assert 429 in statuses_proxy, f"Spoofed left-hand XFF bypassed proxy rate limit! Statuses: {statuses_proxy}"
        assert statuses_proxy[-1] == 429
