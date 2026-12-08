from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

connect_args = {"ssl": {"ssl_mode": "PREFERRED"}} if settings.DB_SSL else {}

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
    connect_args=connect_args,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def ensure_schema_upgrades():
    """Idempotent schema upgrade: creates missing tables and adds new columns without losing data."""
    from app import models  # noqa: F401
    Base.metadata.create_all(bind=engine)

    insp = inspect(engine)
    user_cols = {c["name"] for c in insp.get_columns("users")}
    rec_cols = {c["name"] for c in insp.get_columns("recommendations")}
    order_cols = {c["name"] for c in insp.get_columns("orders")}

    with engine.connect() as conn:
        if "last_login_at" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN last_login_at DATETIME NULL"))
            conn.commit()
        if "google_id" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN google_id VARCHAR(100) NULL"))
            conn.commit()
        if "avatar_url" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN avatar_url MEDIUMTEXT NULL"))
            conn.commit()
        else:
            av_col = next((c for c in insp.get_columns("users") if c["name"] == "avatar_url"), None)
            if av_col and "CHAR" in str(av_col.get("type", "")).upper():
                conn.execute(text("ALTER TABLE users MODIFY COLUMN avatar_url MEDIUMTEXT NULL"))
                conn.commit()
        if "action_payload" not in rec_cols:
            conn.execute(text("ALTER TABLE recommendations ADD COLUMN action_payload JSON NULL"))
            conn.commit()
        if "channel" not in order_cols:
            conn.execute(text("ALTER TABLE orders ADD COLUMN channel VARCHAR(50) DEFAULT 'POS'"))
            conn.commit()
        if "external_order_code" not in order_cols:
            conn.execute(text("ALTER TABLE orders ADD COLUMN external_order_code VARCHAR(100) NULL"))
            conn.commit()
        if "platform_fee" not in order_cols:
            conn.execute(text("ALTER TABLE orders ADD COLUMN platform_fee DECIMAL(18,2) DEFAULT 0"))
            conn.commit()
        if "shipping_fee_seller" not in order_cols:
            conn.execute(text("ALTER TABLE orders ADD COLUMN shipping_fee_seller DECIMAL(18,2) DEFAULT 0"))
            conn.commit()
        if "affiliate_fee" not in order_cols:
            conn.execute(text("ALTER TABLE orders ADD COLUMN affiliate_fee DECIMAL(18,2) DEFAULT 0"))
            conn.commit()
        if "net_profit" not in order_cols:
            conn.execute(text("ALTER TABLE orders ADD COLUMN net_profit DECIMAL(18,2) NULL"))
            conn.commit()

        # Multi-Tenant Workspace columns (idempotent, defaults to Workspace #1)
        for tbl in ("users", "products", "customers", "orders"):
            cols = {c["name"] for c in insp.get_columns(tbl)}
            if "workspace_id" not in cols:
                conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN workspace_id INT NOT NULL DEFAULT 1"))
                conn.commit()

        # Ensure Default Workspace #1 exists
        ws_exists = conn.execute(text("SELECT COUNT(*) FROM workspaces WHERE id = 1")).scalar()
        if not ws_exists:
            conn.execute(text(
                "INSERT INTO workspaces (id, name, slug, plan, created_at, updated_at) "
                "VALUES (1, 'SRMS Demo Store', 'srms-demo-store', 'Business', NOW(), NOW())"
            ))
            conn.commit()

        # Ensure the 5 core RBAC roles always exist (critical for fresh Production / TiDB databases)
        default_roles = [
            (1, "admin"),
            (2, "manager"),
            (3, "staff"),
            (4, "director"),
            (5, "customer_service"),
        ]
        for r_id, r_name in default_roles:
            exists = conn.execute(text("SELECT COUNT(*) FROM roles WHERE id = :id"), {"id": r_id}).scalar()
            if not exists:
                conn.execute(
                    text("INSERT INTO roles (id, name, created_at, updated_at) VALUES (:id, :name, NOW(), NOW())"),
                    {"id": r_id, "name": r_name},
                )
        conn.commit()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
