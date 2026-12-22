from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import settings

_db_url = settings.DATABASE_URL
_is_sqlite = _db_url.startswith("sqlite")

_connect_args = {"check_same_thread": False} if _is_sqlite else ({"ssl": {}} if settings.DB_SSL else {})
_engine_kwargs = {"connect_args": _connect_args}
if not _is_sqlite:
    _engine_kwargs.update({"pool_pre_ping": True, "pool_recycle": 3600})

engine = create_engine(_db_url, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def ensure_schema_upgrades(target_engine=None):
    """
    Idempotently creates tables and upgrades existing MySQL databases with full multi-tenant
    workspace_id columns, FKs, indexes, composite PKs, and data backfill into demo workspace #1.
    """
    eng = target_engine or engine
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=eng)

    dialect = eng.dialect.name
    insp = inspect(eng)

    with eng.connect() as conn:
        # Ensure Default Workspace #1 exists before any FK/backfill
        ws_exists = conn.execute(text("SELECT COUNT(*) FROM workspaces WHERE id = 1")).scalar()
        if not ws_exists:
            conn.execute(text(
                "INSERT INTO workspaces (id, name, slug, plan, created_at, updated_at) "
                "VALUES (1, 'SRMS Demo Store', 'srms-demo-store', 'Business', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ))
            conn.commit()

        # Ensure the 5 core RBAC roles always exist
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
                    text("INSERT INTO roles (id, name, created_at, updated_at) VALUES (:id, :name, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"),
                    {"id": r_id, "name": r_name},
                )
        conn.commit()

        # On SQLite (fresh test DB), Base.metadata.create_all already created the exact target schema.
        if dialect != "mysql":
            return

        # --- MySQL-specific idempotent ALTER migrations & backfill ---
        user_cols = {c["name"] for c in insp.get_columns("users")}
        rec_cols = {c["name"] for c in insp.get_columns("recommendations")}
        order_cols = {c["name"] for c in insp.get_columns("orders")}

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

        # 1. Add workspace_id (NOT NULL DEFAULT 1) + index + FK on all tenant-scoped tables
        tenant_tables = [
            "users",
            "suppliers",
            "products",
            "customers",
            "customer_segments",
            "inventory_transactions",
            "price_history",
            "promotions",
            "orders",
            "recommendations",
            "activity_logs",
            "notifications",
            "import_batches",
        ]
        for tbl in tenant_tables:
            cols = {c["name"] for c in insp.get_columns(tbl)}
            added = False
            if "workspace_id" not in cols:
                conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN workspace_id INT NOT NULL DEFAULT 1"))
                conn.commit()
                added = True

            # Ensure index on workspace_id
            idxs = {ix["name"] for ix in insp.get_indexes(tbl)}
            idx_name = f"ix_{tbl}_workspace_id"
            if idx_name not in idxs:
                try:
                    conn.execute(text(f"CREATE INDEX {idx_name} ON {tbl} (workspace_id)"))
                    conn.commit()
                except Exception:
                    conn.rollback()

            # Ensure FK to workspaces(id)
            fks = {fk["name"] for fk in insp.get_foreign_keys(tbl) if fk.get("name")}
            fk_name = f"fk_{tbl}_workspace_id"
            if fk_name not in fks:
                try:
                    conn.execute(text(
                        f"ALTER TABLE {tbl} ADD CONSTRAINT {fk_name} "
                        f"FOREIGN KEY (workspace_id) REFERENCES workspaces(id)"
                    ))
                    conn.commit()
                except Exception:
                    conn.rollback()

            # Backfill from parent entity if column was just added
            if added:
                backfill_sql = {
                    "customer_segments": (
                        "UPDATE customer_segments cs JOIN customers c ON cs.customer_id = c.id "
                        "SET cs.workspace_id = c.workspace_id"
                    ),
                    "inventory_transactions": (
                        "UPDATE inventory_transactions it JOIN products p ON it.product_id = p.id "
                        "SET it.workspace_id = p.workspace_id"
                    ),
                    "price_history": (
                        "UPDATE price_history ph JOIN products p ON ph.product_id = p.id "
                        "SET ph.workspace_id = p.workspace_id"
                    ),
                    "activity_logs": (
                        "UPDATE activity_logs al JOIN users u ON al.user_id = u.id "
                        "SET al.workspace_id = u.workspace_id"
                    ),
                    "import_batches": (
                        "UPDATE import_batches ib JOIN users u ON ib.user_id = u.id "
                        "SET ib.workspace_id = u.workspace_id"
                    ),
                }.get(tbl)
                if backfill_sql:
                    try:
                        conn.execute(text(backfill_sql))
                        conn.commit()
                    except Exception:
                        conn.rollback()

        # 2. RevenueDaily -> composite PK (workspace_id, date)
        rd_cols = {c["name"] for c in insp.get_columns("revenue_daily")}
        if "workspace_id" not in rd_cols:
            conn.execute(text("ALTER TABLE revenue_daily ADD COLUMN workspace_id INT NOT NULL DEFAULT 1 FIRST"))
            conn.execute(text("ALTER TABLE revenue_daily DROP PRIMARY KEY, ADD PRIMARY KEY (workspace_id, date)"))
            try:
                conn.execute(text(
                    "ALTER TABLE revenue_daily ADD CONSTRAINT fk_revenue_daily_workspace_id "
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id)"
                ))
            except Exception:
                pass
            conn.commit()

        # 3. SystemSetting -> composite PK (workspace_id, key) + migrate legacy "workspace:<id>" keys
        ss_cols = {c["name"] for c in insp.get_columns("system_settings")}
        if "workspace_id" not in ss_cols:
            conn.execute(text("ALTER TABLE system_settings ADD COLUMN workspace_id INT NOT NULL DEFAULT 1 FIRST"))
            conn.execute(text("ALTER TABLE system_settings DROP PRIMARY KEY, ADD PRIMARY KEY (workspace_id, `key`)"))
            # Migrate any legacy "workspace:<ws_id>" rows into (workspace_id=<ws_id>, key='workspace')
            legacy_rows = conn.execute(text("SELECT `key` FROM system_settings WHERE `key` LIKE 'workspace:%'")).fetchall()
            for (legacy_key,) in legacy_rows:
                try:
                    ws_num = int(legacy_key.split(":", 1)[1])
                    conn.execute(
                        text("UPDATE system_settings SET workspace_id = :ws, `key` = 'workspace' WHERE `key` = :lk"),
                        {"ws": ws_num, "lk": legacy_key},
                    )
                except Exception:
                    pass
            try:
                conn.execute(text(
                    "ALTER TABLE system_settings ADD CONSTRAINT fk_system_settings_workspace_id "
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id)"
                ))
            except Exception:
                pass
            conn.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
