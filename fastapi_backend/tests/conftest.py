import os
import sys
import tempfile
from datetime import datetime, timedelta, date
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

# MUST be set BEFORE importing app.config / app.database / app.main so tests NEVER touch real prod DB!
# If the caller explicitly sets DATABASE_URL (e.g. pointing to an isolated MySQL 8 test DB),
# honor it ONLY when the DB name contains 'test' or PYTEST_ALLOW_EXTERNAL_DB=1.
_ext_db_url = os.environ.get("DATABASE_URL", "").strip()
if _ext_db_url:
    _lower_url = _ext_db_url.lower()
    if "sqlite" not in _lower_url and "test" not in _lower_url and os.environ.get("PYTEST_ALLOW_EXTERNAL_DB") != "1":
        raise RuntimeError(
            f"Refusing to run pytest against non-test DATABASE_URL: {_ext_db_url}. "
            "Use a database name containing 'test' (e.g. srms_test) or unset DATABASE_URL."
        )
else:
    _TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="srms_pytest_db_"))
    _TEST_DB_FILE = _TEST_DB_DIR / "srms_test.sqlite3"
    os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_FILE.as_posix()}"

os.environ["APP_ENV"] = "testing"
os.environ["SECRET_KEY"] = "pytest-isolated-secret-key-at-least-32-chars-long!!"

import pytest
from sqlalchemy import text
from fastapi.testclient import TestClient

from app.database import Base, engine, SessionLocal
from app.main import app
from app.auth import get_password_hash, create_access_token
from app.security import RateLimitMiddleware
from app.tenant import tenant_context, reset_tenant_context
from app.models import (
    Workspace, Role, User, Category, Brand, Supplier, Product,
    Customer, CustomerSegment, Order, OrderDetail, Payment,
    Promotion, PromotionProduct, Recommendation, ActivityLog,
    Notification, ImportBatch, InventoryTransaction, PriceHistory,
    RevenueDaily, SystemSetting,
)


def _clear_rate_limit_buckets():
    """Walk Starlette's middleware stack and clear RateLimitMiddleware buckets between tests."""
    stack = getattr(app, "middleware_stack", None)
    visited = set()
    while stack is not None and id(stack) not in visited:
        visited.add(id(stack))
        if isinstance(stack, RateLimitMiddleware):
            stack._buckets.clear()
        stack = getattr(stack, "app", None)


def _make_token(user: User, role_name: str) -> str:
    return create_access_token(
        data={
            "sub": str(user.id),
            "email": user.email,
            "role": role_name,
            "ws": user.workspace_id,
        }
    )


@pytest.fixture(autouse=True)
def isolated_db():
    """Reset the isolated test DB (SQLite or MySQL test schema) before every test."""
    reset_tenant_context()
    _clear_rate_limit_buckets()
    if engine.dialect.name == "mysql":
        with engine.connect() as conn:
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
            conn.commit()
        Base.metadata.drop_all(bind=engine)
        with engine.connect() as conn:
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))
            conn.commit()
    else:
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    reset_tenant_context()


@pytest.fixture()
def client():
    with TestClient(app) as c:
        _clear_rate_limit_buckets()
        yield c


@pytest.fixture()
def two_workspaces():
    """
    Creates two completely separate workspaces (A and B) with distinct sentinel strings
    in every tenant-scoped table, plus all 5 RBAC roles in Workspace A.
    """
    db = SessionLocal()
    now = datetime.utcnow()
    today = date.today()
    past_day = today - timedelta(days=5)
    past_dt = datetime(past_day.year, past_day.month, past_day.day, 10, 0, 0)

    try:
        # 1. Global Roles, Category, Brand (reuse seeded roles if lifespan already ran)
        roles = {}
        for rname in ["admin", "director", "manager", "staff", "customer_service"]:
            r = db.query(Role).filter(Role.name == rname).first()
            if not r:
                r = Role(name=rname)
                db.add(r)
                db.flush()
            roles[rname] = r
        cat = Category(name="Shared Electronics", created_at=now, updated_at=now)
        brand = Brand(name="Shared BrandX", created_at=now, updated_at=now)
        ws_a = Workspace(name="Alpha Store WS_A", slug="alpha-store-a", plan="Pro", created_at=now, updated_at=now)
        ws_b = Workspace(name="Beta Secret Store WS_B", slug="beta-store-b", plan="Pro", created_at=now, updated_at=now)
        db.add_all([cat, brand, ws_a, ws_b])
        db.flush()
        cat_id = cat.id
        brand_id = brand.id

        pw_hash = get_password_hash("Password123!")

        def _seed_workspace(ws: Workspace, tag: str, create_all_roles: bool):
            with tenant_context(ws.id):
                users = {}
                role_list = ["admin", "director", "manager", "staff", "customer_service"] if create_all_roles else ["admin"]
                for rname in role_list:
                    u = User(
                        workspace_id=ws.id,
                        role_id=roles[rname].id,
                        name=f"{tag}_User_{rname}",
                        email=f"{tag.lower()}_{rname}@example.com",
                        password=pw_hash,
                        status="Active",
                        created_at=now,
                        updated_at=now,
                    )
                    db.add(u)
                    users[rname] = u
                db.flush()
                ws.owner_id = users["admin"].id

                supplier = Supplier(
                    workspace_id=ws.id,
                    name=f"{tag}_PrivateSupplier",
                    contact_info=f"{tag.lower()}@supplier.secret",
                    created_at=now,
                    updated_at=now,
                )
                db.add(supplier)
                db.flush()

                # Two products: prod1 (healthy stock), prod2 (low stock for insights/recommendations)
                p1 = Product(
                    workspace_id=ws.id,
                    category_id=cat.id,
                    brand_id=brand.id,
                    supplier_id=supplier.id,
                    name=f"{tag}_Flagship_Product",
                    sku=f"{tag}-SKU-001",
                    cost_price=100_000,
                    base_price=250_000,
                    current_price=250_000,
                    stock_quantity=50,
                    reorder_level=10,
                    status="Active",
                    created_at=now,
                    updated_at=now,
                )
                p2 = Product(
                    workspace_id=ws.id,
                    category_id=cat.id,
                    brand_id=brand.id,
                    supplier_id=supplier.id,
                    name=f"{tag}_LowStock_Product",
                    sku=f"{tag}-SKU-002",
                    cost_price=50_000,
                    base_price=120_000,
                    current_price=120_000,
                    stock_quantity=3,
                    reorder_level=15,
                    status="Active",
                    created_at=now,
                    updated_at=now,
                )
                db.add_all([p1, p2])
                db.flush()

                cust = Customer(
                    workspace_id=ws.id,
                    name=f"{tag}_VIP_Customer",
                    email=f"{tag.lower()}_cust@secret.test",
                    phone=f"09{ws.id:08d}"[:10],
                    address=f"{tag} Private St",
                    total_spending=500_000,
                    total_orders=2,
                    last_purchase_date=past_dt,
                    created_at=past_dt,
                    updated_at=now,
                )
                db.add(cust)
                db.flush()

                seg = CustomerSegment(
                    workspace_id=ws.id,
                    customer_id=cust.id,
                    r_score=4,
                    f_score=4,
                    m_score=5,
                    segment_name="At Risk" if tag == "BETA" else "Champions",
                    is_vip=True,
                    calculated_at=now,
                )
                db.add(seg)

                promo = Promotion(
                    workspace_id=ws.id,
                    name=f"{tag}_Summer_Promo",
                    discount_type="PERCENT",
                    discount_value=10,
                    start_date=now - timedelta(days=2),
                    end_date=now + timedelta(days=10),
                    min_order_value=0,
                    status="Active",
                    created_by=users["admin"].id,
                    created_at=now,
                    updated_at=now,
                )
                db.add(promo)
                db.flush()
                db.add(PromotionProduct(promotion_id=promo.id, product_id=p1.id))

                # Completed order on past_day
                completed_ord = Order(
                    workspace_id=ws.id,
                    customer_id=cust.id,
                    staff_id=users["admin"].id,
                    channel="POS",
                    external_order_code=f"{tag}-ORD-PAST",
                    total_amount=500_000,
                    discount_amount=0,
                    final_amount=500_000,
                    platform_fee=0,
                    shipping_fee_seller=0,
                    affiliate_fee=0,
                    net_profit=300_000,
                    status="Completed",
                    order_date=past_dt,
                    created_at=past_dt,
                    updated_at=now,
                )
                db.add(completed_ord)
                db.flush()
                db.add(OrderDetail(
                    order_id=completed_ord.id,
                    product_id=p1.id,
                    promotion_id=promo.id,
                    quantity=2,
                    unit_price=250_000,
                    cost_price=100_000,
                    discount_amount=0,
                    total=500_000,
                    profit=300_000,
                ))
                db.add(Payment(
                    order_id=completed_ord.id,
                    payment_method="Cash",
                    amount=500_000,
                    status="Paid",
                    paid_at=past_dt,
                ))

                # Pending order for lifecycle / cross-tenant mutation tests
                pending_ord = Order(
                    workspace_id=ws.id,
                    customer_id=cust.id,
                    staff_id=users["admin"].id,
                    channel="POS",
                    external_order_code=f"{tag}-ORD-PEND",
                    total_amount=250_000,
                    discount_amount=0,
                    final_amount=250_000,
                    net_profit=150_000,
                    status="Pending",
                    order_date=now,
                    created_at=now,
                    updated_at=now,
                )
                db.add(pending_ord)
                db.flush()
                db.add(OrderDetail(
                    order_id=pending_ord.id,
                    product_id=p1.id,
                    quantity=1,
                    unit_price=250_000,
                    cost_price=100_000,
                    discount_amount=0,
                    total=250_000,
                    profit=150_000,
                ))

                # RevenueDaily for past_day & yesterday
                rev_base = 500_000 if tag == "ALPHA" else 9_999_000
                prof_base = 300_000 if tag == "ALPHA" else 7_777_000
                db.add(RevenueDaily(
                    workspace_id=ws.id,
                    date=past_day,
                    total_revenue=rev_base,
                    total_profit=prof_base,
                    total_orders=1,
                ))
                db.add(RevenueDaily(
                    workspace_id=ws.id,
                    date=today - timedelta(days=1),
                    total_revenue=rev_base,
                    total_profit=prof_base,
                    total_orders=2,
                ))

                rec = Recommendation(
                    workspace_id=ws.id,
                    type="Inventory",
                    target_type="product",
                    target_id=p2.id,
                    reason=f"{tag}_Restock_Reason_Secret",
                    recommended_action=f"Restock 30 units of {tag}_LowStock_Product",
                    action_payload={"action": "restock", "quantity": 30},
                    status="Pending",
                    generated_at=now,
                )
                db.add(rec)

                act = ActivityLog(
                    workspace_id=ws.id,
                    user_id=users["admin"].id,
                    action="seed.created",
                    subject_type="workspace",
                    subject_id=ws.id,
                    description=f"{tag}_Activity_Secret_Entry",
                    metadata_={"tag": tag},
                    created_at=now,
                )
                db.add(act)

                notif = Notification(
                    workspace_id=ws.id,
                    type="system",
                    title=f"{tag}_Notification_Secret",
                    message=f"{tag} private alert",
                    severity="info",
                    is_read=False,
                    created_at=now,
                )
                db.add(notif)

                batch = ImportBatch(
                    workspace_id=ws.id,
                    user_id=users["admin"].id,
                    channel="Shopee",
                    filename=f"{tag}_secret_import.xlsx",
                    total_rows=10,
                    imported_orders=10,
                    total_revenue=rev_base,
                    total_fees=50_000,
                    net_profit=prof_base,
                    created_at=now,
                )
                db.add(batch)

                db.add(InventoryTransaction(
                    workspace_id=ws.id,
                    product_id=p1.id,
                    user_id=users["admin"].id,
                    type="IN",
                    quantity=50,
                    note=f"{tag}_Initial_Stock",
                    created_at=past_dt,
                ))

                db.add(PriceHistory(
                    workspace_id=ws.id,
                    product_id=p1.id,
                    old_price=240_000,
                    new_price=250_000,
                    changed_by=users["admin"].id,
                    changed_at=past_dt,
                ))

                db.add(SystemSetting(
                    workspace_id=ws.id,
                    key="workspace",
                    value={
                        "general": {
                            "companyName": f"{tag}_Company_Name",
                            "currency": "VND",
                            "taxRate": 10 if tag == "ALPHA" else 8,
                        },
                        "payment": {
                            "vietqrBankId": "VCB" if tag == "ALPHA" else "MB",
                            "vietqrAccountNo": f"{tag}-ACC-999",
                            "vietqrAccountName": f"{tag} HOLDER",
                        },
                        "integrations": {
                            "geminiApiKey": f"AIza-{tag}-SECRET-KEY-123456",
                            "telegramBotToken": f"999:{tag}-TELEGRAM-SECRET",
                            "telegramChatId": f"{tag}-CHAT-1",
                        },
                    },
                    updated_at=now,
                ))
                db.flush()

                return {
                    "workspace_id": ws.id,
                    "users": {k: v.id for k, v in users.items()},
                    "tokens": {k: _make_token(v, k) for k, v in users.items()},
                    "headers": {k: {"Authorization": f"Bearer {_make_token(v, k)}"} for k, v in users.items()},
                    "supplier_id": supplier.id,
                    "product_id": p1.id,
                    "low_stock_product_id": p2.id,
                    "customer_id": cust.id,
                    "promo_id": promo.id,
                    "completed_order_id": completed_ord.id,
                    "pending_order_id": pending_ord.id,
                    "rec_id": rec.id,
                    "notif_id": notif.id,
                    "batch_id": batch.id,
                    "past_day": past_day,
                }

        data_a = _seed_workspace(ws_a, "ALPHA", create_all_roles=True)
        data_b = _seed_workspace(ws_b, "BETA", create_all_roles=False)
        db.commit()

        return {"A": data_a, "B": data_b, "category_id": cat_id, "brand_id": brand_id}
    finally:
        db.close()
