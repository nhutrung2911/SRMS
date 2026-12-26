import random
from datetime import datetime, timedelta
from sqlalchemy import text
from app.database import engine, SessionLocal, Base
from app.models import (
    Workspace, Role, User, Category, Brand, Supplier, Product, Promotion, PromotionProduct,
    Customer, Order, OrderDetail, Payment, InventoryTransaction, RevenueDaily
)
from app.auth import get_password_hash
from app.tenant import tenant_context

def run_seed():
    print("Recreating all tables via SQLAlchemy...")
    with engine.connect() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0;"))
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1;"))
        conn.commit()

    db = SessionLocal()
    try:
        now = datetime.utcnow()
        pwd_hash = get_password_hash("password")

        # 0. Demo Workspace #1
        ws = Workspace(
            id=1,
            name="SRMS Demo Store",
            slug="srms-demo-store",
            plan="Business",
            created_at=now,
            updated_at=now,
        )
        db.add(ws)

        # 1. Roles (IDs 1..5 matching frontend expectations)
        roles_data = [
            Role(id=1, name="admin", created_at=now, updated_at=now),
            Role(id=2, name="manager", created_at=now, updated_at=now),
            Role(id=3, name="staff", created_at=now, updated_at=now),
            Role(id=4, name="director", created_at=now, updated_at=now),
            Role(id=5, name="customer_service", created_at=now, updated_at=now),
        ]
        db.add_all(roles_data)
        db.flush()

        with tenant_context(ws.id):
            # 2. Users
            users_data = [
                User(workspace_id=ws.id, role_id=1, name="Admin User", email="admin@srms.com", password=pwd_hash, status="Active", created_at=now, updated_at=now),
                User(workspace_id=ws.id, role_id=2, name="Manager User", email="manager@srms.com", password=pwd_hash, status="Active", created_at=now, updated_at=now),
                User(workspace_id=ws.id, role_id=3, name="Staff 1", email="staff1@srms.com", password=pwd_hash, status="Active", created_at=now, updated_at=now),
                User(workspace_id=ws.id, role_id=3, name="Staff 2", email="staff2@srms.com", password=pwd_hash, status="Active", created_at=now, updated_at=now),
                User(workspace_id=ws.id, role_id=4, name="Director User", email="director@srms.com", password=pwd_hash, status="Active", created_at=now, updated_at=now),
                User(workspace_id=ws.id, role_id=5, name="Customer Service User", email="cs@srms.com", password=pwd_hash, status="Active", created_at=now, updated_at=now),
            ]
            db.add_all(users_data)
            db.flush()
            ws.owner_id = users_data[0].id

            # 3. Catalog (Categories & Brands seeded as global standard workspace_id=None; Suppliers per-workspace)
            cats = [
                Category(workspace_id=None, name="Electronics", created_at=now, updated_at=now),
                Category(workspace_id=None, name="Fashion", created_at=now, updated_at=now),
                Category(workspace_id=None, name="Home & Living", created_at=now, updated_at=now),
            ]
            brands = [
                Brand(workspace_id=None, name="Apple", created_at=now, updated_at=now),
                Brand(workspace_id=None, name="Nike", created_at=now, updated_at=now),
                Brand(workspace_id=None, name="Samsung", created_at=now, updated_at=now),
            ]
            suppliers = [
                Supplier(workspace_id=ws.id, name="Supplier Alpha", contact_info="alpha@supply.vn", created_at=now, updated_at=now),
                Supplier(workspace_id=ws.id, name="Supplier Beta", contact_info="beta@supply.vn", created_at=now, updated_at=now),
            ]
            db.add_all(cats + brands + suppliers)
            db.flush()

            # 4. Products (50 items)
            products = []
            fast_ids, slow_ids = [], []
            for i in range(1, 51):
                is_fast = i <= 10
                is_slow = i >= 41
                cost = random.randint(100, 500) * 1000
                margin = random.randint(22, 50) / 100.0
                base = round(cost * (1 + margin), -3)
                init_stock = random.randint(250, 500) if is_slow else (random.randint(2000, 4500) if is_fast else random.randint(500, 1500))

                p = Product(
                    workspace_id=ws.id,
                    category_id=cats[0].id if is_fast else (cats[1].id if not is_slow else cats[2].id),
                    brand_id=brands[i % len(brands)].id,
                    supplier_id=suppliers[i % len(suppliers)].id,
                    name=f"Product {i}" + (" (Best)" if is_fast else (" (Slow)" if is_slow else "")),
                    sku=f"SKU-{i:04d}",
                    cost_price=cost,
                    base_price=base,
                    current_price=base,
                    stock_quantity=init_stock,
                    reorder_level=50,
                    status="Active",
                    created_at=now,
                    updated_at=now,
                )
                db.add(p)
                db.flush()
                products.append(p)
                if is_fast:
                    fast_ids.append(p.id)
                if is_slow:
                    slow_ids.append(p.id)

                db.add(InventoryTransaction(
                    workspace_id=ws.id,
                    product_id=p.id,
                    type="IN",
                    quantity=init_stock,
                    reference_type="adjustment",
                    note="Initial Stock",
                    created_at=now - timedelta(days=365),
                ))

            # 5. Customers (200)
            customers = []
            for i in range(1, 201):
                c = Customer(
                    workspace_id=ws.id,
                    name=f"Customer {i}",
                    email=f"customer{i}@example.com",
                    phone=f"090{i:07d}",
                    created_at=now - timedelta(days=random.randint(10, 365)),
                    updated_at=now,
                )
                db.add(c)
                customers.append(c)
            db.flush()

            # 6. Orders over 365 days
            prod_map = {p.id: p for p in products}
            all_pids = list(prod_map.keys())
            cur_day = (now - timedelta(days=365)).replace(hour=0, minute=0, second=0, microsecond=0)

            while cur_day <= now:
                base_orders = random.randint(2, 6)
                if cur_day.month in (11, 12):
                    base_orders = random.randint(8, 16)
                elif cur_day.weekday() in (5, 6):
                    base_orders += 2

                day_rev, day_prof, day_cnt = 0.0, 0.0, 0
                for _ in range(base_orders):
                    cust = random.choice(customers[:40]) if random.random() < 0.75 else random.choice(customers)
                    ord_dt = cur_day + timedelta(hours=random.randint(8, 21), minutes=random.randint(0, 59))
                    lines = random.randint(1, 3)

                    ord_total, ord_prof = 0.0, 0.0
                    line_objs = []
                    for _ in range(lines):
                        pid = random.choice(fast_ids) if random.random() < 0.6 else random.choice(all_pids)
                        prod = prod_map[pid]
                        if prod.stock_quantity <= 0:
                            continue
                        qty = min(random.randint(1, 3), prod.stock_quantity)
                        prod.stock_quantity -= qty
                        line_tot = float(prod.current_price) * qty
                        line_prf = line_tot - float(prod.cost_price) * qty
                        ord_total += line_tot
                        ord_prof += line_prf
                        line_objs.append((prod, qty, line_tot, line_prf))

                    if not line_objs:
                        continue

                    o = Order(
                        workspace_id=ws.id,
                        customer_id=cust.id,
                        staff_id=random.choice([3, 4]),
                        total_amount=ord_total,
                        discount_amount=0,
                        final_amount=ord_total,
                        net_profit=ord_prof,
                        status="Completed",
                        order_date=ord_dt,
                        created_at=ord_dt,
                        updated_at=ord_dt,
                    )
                    db.add(o)
                    db.flush()

                    for prod, qty, line_tot, line_prf in line_objs:
                        db.add(OrderDetail(
                            order_id=o.id,
                            product_id=prod.id,
                            quantity=qty,
                            unit_price=prod.current_price,
                            cost_price=prod.cost_price,
                            discount_amount=0,
                            total=line_tot,
                            profit=line_prf,
                        ))

                    cust.total_spending = float(cust.total_spending or 0) + ord_total
                    cust.total_orders = (cust.total_orders or 0) + 1
                    cust.last_purchase_date = ord_dt

                    day_rev += ord_total
                    day_prof += ord_prof
                    day_cnt += 1

                if day_cnt > 0:
                    db.add(RevenueDaily(
                        workspace_id=ws.id,
                        date=cur_day.date(),
                        total_revenue=day_rev,
                        total_profit=day_prof,
                        total_orders=day_cnt,
                        created_at=cur_day,
                        updated_at=cur_day,
                    ))
                cur_day += timedelta(days=1)

            db.commit()
        print("Seeded core operational data. Running Dynamic RFM & Recommendation Engine...")

        from app.services.rfm_service import RfmService
        from app.services.recommendation_engine import RecommendationEngine
        RfmService.recompute_all(db, workspace_id=ws.id)
        RecommendationEngine.generate_recommendations(db, workspace_id=ws.id)
        print("Seeding completed successfully!")
    finally:
        db.close()

if __name__ == "__main__":
    run_seed()
