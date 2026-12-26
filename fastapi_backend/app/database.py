import os
from typing import Dict, Optional
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import settings

QUARANTINE_WORKSPACE_SLUG = "system-quarantine-orphans"
QUARANTINE_WORKSPACE_PLAN = "Quarantined"


class OrphanTenantDataError(RuntimeError):
    """Raised when legacy rows cannot be attributed to a workspace and orphan_policy='fail'."""

    def __init__(self, orphan_counts: Dict[str, int]):
        self.orphan_counts = orphan_counts
        summary = ", ".join(f"{tbl}={cnt}" for tbl, cnt in sorted(orphan_counts.items()))
        super().__init__(
            f"Migration halted: unowned rows without derivable workspace_id detected ({summary}). "
            f"Assign ownership manually or re-run with MIGRATION_ORPHAN_POLICY=quarantine "
            f"to isolate them into the non-loginable '{QUARANTINE_WORKSPACE_SLUG}' workspace."
        )


_db_url = settings.DATABASE_URL
_is_sqlite = _db_url.startswith("sqlite")

_connect_args = {"check_same_thread": False} if _is_sqlite else ({"ssl": {}} if settings.DB_SSL else {})
_engine_kwargs = {"connect_args": _connect_args}
if not _is_sqlite:
    _engine_kwargs.update({"pool_pre_ping": True, "pool_recycle": 3600})

engine = create_engine(_db_url, **_engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _get_or_create_quarantine_workspace(conn) -> int:
    row = conn.execute(
        text("SELECT id FROM workspaces WHERE slug = :slug LIMIT 1"),
        {"slug": QUARANTINE_WORKSPACE_SLUG},
    ).first()
    if row:
        return int(row[0])
    conn.execute(
        text(
            "INSERT INTO workspaces (name, slug, plan, owner_id, created_at, updated_at) "
            "VALUES ('[Quarantined Orphan Data - No Login]', :slug, :plan, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        ),
        {"slug": QUARANTINE_WORKSPACE_SLUG, "plan": QUARANTINE_WORKSPACE_PLAN},
    )
    conn.commit()
    row = conn.execute(
        text("SELECT id FROM workspaces WHERE slug = :slug LIMIT 1"),
        {"slug": QUARANTINE_WORKSPACE_SLUG},
    ).first()
    return int(row[0])


def ensure_schema_upgrades(target_engine=None, orphan_policy: Optional[str] = None) -> dict:
    """
    Idempotently creates tables and upgrades existing MySQL databases with full multi-tenant
    workspace_id columns, FKs, indexes, and composite PKs.

    NEVER backfills unowned legacy rows into demo workspace #1:
    - First derives workspace_id deterministically from parent tables.
    - Counts any remaining rows with workspace_id IS NULL per table.
    - If orphan count > 0:
        * orphan_policy='fail' (default): halts migration and raises OrphanTenantDataError.
        * orphan_policy='quarantine': moves unowned rows into a dedicated non-loginable
          quarantine workspace ('system-quarantine-orphans', plan='Quarantined').
    """
    eng = target_engine or engine
    policy = (orphan_policy or os.getenv("MIGRATION_ORPHAN_POLICY", "fail")).strip().lower()
    if policy not in ("fail", "quarantine"):
        policy = "fail"

    import app.models  # noqa: F401
    dialect = eng.dialect.name
    pre_insp = inspect(eng)

    # On legacy MySQL dumps where users.id is INT UNSIGNED, pre-create workspaces & activity_logs
    # with matching UNSIGNED user_id before Base.metadata.create_all() to avoid MySQL errno 3780.
    if dialect == "mysql":
        existing_tables = set(pre_insp.get_table_names())
        if "users" in existing_tables and "activity_logs" not in existing_tables:
            u_id_col = next((c for c in pre_insp.get_columns("users") if c["name"] == "id"), None)
            if u_id_col and (getattr(u_id_col.get("type"), "unsigned", False) or "UNSIGNED" in str(u_id_col.get("type", "")).upper()):
                if "workspaces" not in existing_tables:
                    app.models.Workspace.__table__.create(bind=eng, checkfirst=True)
                with eng.connect() as conn:
                    conn.execute(text(
                        "CREATE TABLE IF NOT EXISTS activity_logs ("
                        "id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, "
                        "workspace_id INT NOT NULL, "
                        "user_id INT UNSIGNED NOT NULL, "
                        "action VARCHAR(100) NOT NULL, "
                        "subject_type VARCHAR(50) NULL, "
                        "subject_id INT NULL, "
                        "description TEXT NOT NULL, "
                        "metadata JSON NULL, "
                        "created_at DATETIME NULL, "
                        "INDEX ix_activity_logs_workspace_id (workspace_id), "
                        "INDEX ix_activity_logs_user_id (user_id), "
                        "INDEX ix_activity_logs_action (action), "
                        "CONSTRAINT fk_activity_logs_workspace_id FOREIGN KEY (workspace_id) REFERENCES workspaces(id), "
                        "CONSTRAINT fk_activity_logs_user_id FOREIGN KEY (user_id) REFERENCES users(id)"
                        ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                    ))
                    conn.commit()

    Base.metadata.create_all(bind=eng)
    insp = inspect(eng)
    report: dict = {"dialect": dialect, "orphan_counts": {}, "quarantine_workspace_id": None}

    with eng.connect() as conn:
        # Ensure Default Workspace #1 exists (for demo/new installs; NEVER used as orphan dump)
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
            return report

        # --- MySQL-specific idempotent ALTER migrations ---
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

        # 0. Nullable workspace_id on shared-or-tenant taxonomy tables (categories, brands)
        for tax_tbl in ("categories", "brands"):
            t_cols = {c["name"] for c in insp.get_columns(tax_tbl)}
            if "workspace_id" not in t_cols:
                conn.execute(text(f"ALTER TABLE {tax_tbl} ADD COLUMN workspace_id INT NULL"))
                conn.commit()
            idxs = {ix["name"] for ix in insp.get_indexes(tax_tbl)}
            idx_name = f"ix_{tax_tbl}_workspace_id"
            if idx_name not in idxs:
                try:
                    conn.execute(text(f"CREATE INDEX {idx_name} ON {tax_tbl} (workspace_id)"))
                    conn.commit()
                except Exception:
                    conn.rollback()
            fks = {fk["name"] for fk in insp.get_foreign_keys(tax_tbl) if fk.get("name")}
            fk_name = f"fk_{tax_tbl}_workspace_id"
            if fk_name not in fks:
                try:
                    conn.execute(text(
                        f"ALTER TABLE {tax_tbl} ADD CONSTRAINT {fk_name} "
                        f"FOREIGN KEY (workspace_id) REFERENCES workspaces(id)"
                    ))
                    conn.commit()
                except Exception:
                    conn.rollback()

        # Drop legacy global UNIQUE on brands(name) if present -> replace with (workspace_id, name)
        brand_uqs = insp.get_unique_constraints("brands")
        for uq in brand_uqs:
            if uq.get("column_names") == ["name"] and uq.get("name"):
                try:
                    conn.execute(text(f"ALTER TABLE brands DROP INDEX `{uq['name']}`"))
                    conn.commit()
                except Exception:
                    conn.rollback()
        if not any(uq.get("name") == "uq_brands_ws_name" for uq in insp.get_unique_constraints("brands")):
            try:
                conn.execute(text("ALTER TABLE brands ADD CONSTRAINT uq_brands_ws_name UNIQUE (workspace_id, name)"))
                conn.commit()
            except Exception:
                conn.rollback()

        # 1. Stage A: Add nullable workspace_id to every tenant-scoped table missing it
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
        newly_added_tables = set()
        for tbl in tenant_tables:
            cols = {c["name"] for c in insp.get_columns(tbl)}
            if "workspace_id" not in cols:
                conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN workspace_id INT NULL"))
                conn.commit()
                newly_added_tables.add(tbl)

        rd_cols = {c["name"] for c in insp.get_columns("revenue_daily")}
        rd_needs_pk = "workspace_id" not in rd_cols
        if rd_needs_pk:
            conn.execute(text("ALTER TABLE revenue_daily ADD COLUMN workspace_id INT NULL FIRST"))
            conn.commit()

        ss_cols = {c["name"] for c in insp.get_columns("system_settings")}
        ss_needs_pk = "workspace_id" not in ss_cols
        if ss_needs_pk:
            conn.execute(text("ALTER TABLE system_settings ADD COLUMN workspace_id INT NULL FIRST"))
            conn.commit()

        # 2. Stage B: Deterministic parent-join backfill ONLY (never blindly assign workspace #1)
        backfill_steps = [
            (
                "orders",
                "UPDATE orders o JOIN customers c ON o.customer_id = c.id "
                "SET o.workspace_id = c.workspace_id WHERE o.workspace_id IS NULL AND c.workspace_id IS NOT NULL",
            ),
            (
                "customer_segments",
                "UPDATE customer_segments cs JOIN customers c ON cs.customer_id = c.id "
                "SET cs.workspace_id = c.workspace_id WHERE cs.workspace_id IS NULL AND c.workspace_id IS NOT NULL",
            ),
            (
                "inventory_transactions",
                "UPDATE inventory_transactions it JOIN products p ON it.product_id = p.id "
                "SET it.workspace_id = p.workspace_id WHERE it.workspace_id IS NULL AND p.workspace_id IS NOT NULL",
            ),
            (
                "price_history",
                "UPDATE price_history ph JOIN products p ON ph.product_id = p.id "
                "SET ph.workspace_id = p.workspace_id WHERE ph.workspace_id IS NULL AND p.workspace_id IS NOT NULL",
            ),
            (
                "activity_logs",
                "UPDATE activity_logs al JOIN users u ON al.user_id = u.id "
                "SET al.workspace_id = u.workspace_id WHERE al.workspace_id IS NULL AND u.workspace_id IS NOT NULL",
            ),
            (
                "import_batches",
                "UPDATE import_batches ib JOIN users u ON ib.user_id = u.id "
                "SET ib.workspace_id = u.workspace_id WHERE ib.workspace_id IS NULL AND u.workspace_id IS NOT NULL",
            ),
            (
                "promotions",
                "UPDATE promotions pr JOIN users u ON pr.created_by = u.id "
                "SET pr.workspace_id = u.workspace_id WHERE pr.workspace_id IS NULL AND u.workspace_id IS NOT NULL",
            ),
            (
                "promotions",
                "UPDATE promotions pr JOIN promotion_products pp ON pp.promotion_id = pr.id "
                "JOIN products p ON pp.product_id = p.id "
                "SET pr.workspace_id = p.workspace_id WHERE pr.workspace_id IS NULL AND p.workspace_id IS NOT NULL",
            ),
            (
                "recommendations",
                "UPDATE recommendations r JOIN products p ON r.target_type = 'product' AND r.target_id = p.id "
                "SET r.workspace_id = p.workspace_id WHERE r.workspace_id IS NULL AND p.workspace_id IS NOT NULL",
            ),
            (
                "recommendations",
                "UPDATE recommendations r JOIN customers c ON r.target_type = 'customer' AND r.target_id = c.id "
                "SET r.workspace_id = c.workspace_id WHERE r.workspace_id IS NULL AND c.workspace_id IS NOT NULL",
            ),
            (
                "suppliers",
                "UPDATE suppliers s JOIN products p ON p.supplier_id = s.id "
                "SET s.workspace_id = p.workspace_id WHERE s.workspace_id IS NULL AND p.workspace_id IS NOT NULL",
            ),
        ]
        for _, sql in backfill_steps:
            try:
                conn.execute(text(sql))
                conn.commit()
            except Exception:
                conn.rollback()

        # Migrate legacy "workspace:<ws_id>" rows in system_settings deterministically
        if ss_needs_pk:
            legacy_rows = conn.execute(
                text("SELECT `key` FROM system_settings WHERE `key` LIKE 'workspace:%' AND workspace_id IS NULL")
            ).fetchall()
            for (legacy_key,) in legacy_rows:
                try:
                    ws_num = int(legacy_key.split(":", 1)[1])
                    conn.execute(
                        text("UPDATE system_settings SET workspace_id = :ws, `key` = 'workspace' WHERE `key` = :lk"),
                        {"ws": ws_num, "lk": legacy_key},
                    )
                except Exception:
                    pass
            conn.commit()

        # 3. Stage C: Count unowned orphan rows across all tenant tables
        all_strict_tables = tenant_tables + ["revenue_daily", "system_settings"]
        orphan_counts: Dict[str, int] = {}
        for tbl in all_strict_tables:
            cnt = int(conn.execute(text(f"SELECT COUNT(*) FROM {tbl} WHERE workspace_id IS NULL")).scalar() or 0)
            if cnt > 0:
                orphan_counts[tbl] = cnt

        report["orphan_counts"] = orphan_counts

        if orphan_counts:
            if policy == "fail":
                raise OrphanTenantDataError(orphan_counts)
            # policy == "quarantine": isolate orphans into non-loginable quarantine workspace
            q_ws_id = _get_or_create_quarantine_workspace(conn)
            report["quarantine_workspace_id"] = q_ws_id
            for tbl in orphan_counts:
                conn.execute(
                    text(f"UPDATE {tbl} SET workspace_id = :qws WHERE workspace_id IS NULL"),
                    {"qws": q_ws_id},
                )
            conn.commit()

        # 4. Stage D: Enforce NOT NULL + indexes + FKs + composite PKs
        for tbl in tenant_tables:
            col_info = next((c for c in insp.get_columns(tbl) if c["name"] == "workspace_id"), None)
            if tbl in newly_added_tables or (col_info and col_info.get("nullable", True)):
                conn.execute(text(f"ALTER TABLE {tbl} MODIFY COLUMN workspace_id INT NOT NULL"))
                conn.commit()

            idxs = {ix["name"] for ix in insp.get_indexes(tbl)}
            idx_name = f"ix_{tbl}_workspace_id"
            if idx_name not in idxs:
                try:
                    conn.execute(text(f"CREATE INDEX {idx_name} ON {tbl} (workspace_id)"))
                    conn.commit()
                except Exception:
                    conn.rollback()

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

        # Upgrade per-workspace UNIQUE constraints on products(workspace_id, sku) & customers(workspace_id, email)
        for tbl, single_col, uq_name in [
            ("products", "sku", "uq_products_ws_sku"),
            ("customers", "email", "uq_customers_ws_email"),
        ]:
            for uq in insp.get_unique_constraints(tbl):
                if uq.get("column_names") == [single_col] and uq.get("name"):
                    try:
                        conn.execute(text(f"ALTER TABLE {tbl} DROP INDEX `{uq['name']}`"))
                        conn.commit()
                    except Exception:
                        conn.rollback()
            if not any(uq.get("name") == uq_name for uq in insp.get_unique_constraints(tbl)):
                try:
                    conn.execute(text(f"ALTER TABLE {tbl} ADD CONSTRAINT {uq_name} UNIQUE (workspace_id, {single_col})"))
                    conn.commit()
                except Exception:
                    conn.rollback()

        # Normalize empty external_order_code strings to NULL and enforce uq_orders_ws_channel_extcode
        try:
            conn.execute(text("UPDATE orders SET external_order_code = NULL WHERE external_order_code = ''"))
            conn.commit()
        except Exception:
            conn.rollback()
        if not any(uq.get("name") == "uq_orders_ws_channel_extcode" for uq in insp.get_unique_constraints("orders")):
            try:
                conn.execute(text(
                    "ALTER TABLE orders ADD CONSTRAINT uq_orders_ws_channel_extcode "
                    "UNIQUE (workspace_id, channel, external_order_code)"
                ))
                conn.commit()
            except Exception:
                conn.rollback()

        # RevenueDaily -> composite PK (workspace_id, date)
        # Note: On TiDB Cloud (clustered index tables), ALTER TABLE DROP PRIMARY KEY is unsupported
        # and requires a shadow-table create/copy/swap migration instead.
        if rd_needs_pk:
            conn.execute(text("ALTER TABLE revenue_daily MODIFY COLUMN workspace_id INT NOT NULL"))
            conn.execute(text("ALTER TABLE revenue_daily DROP PRIMARY KEY, ADD PRIMARY KEY (workspace_id, date)"))
            try:
                conn.execute(text(
                    "ALTER TABLE revenue_daily ADD CONSTRAINT fk_revenue_daily_workspace_id "
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id)"
                ))
            except Exception:
                pass
            conn.commit()

        # SystemSetting -> composite PK (workspace_id, key)
        if ss_needs_pk:
            conn.execute(text("ALTER TABLE system_settings MODIFY COLUMN workspace_id INT NOT NULL"))
            conn.execute(text("ALTER TABLE system_settings DROP PRIMARY KEY, ADD PRIMARY KEY (workspace_id, `key`)"))
            try:
                conn.execute(text(
                    "ALTER TABLE system_settings ADD CONSTRAINT fk_system_settings_workspace_id "
                    "FOREIGN KEY (workspace_id) REFERENCES workspaces(id)"
                ))
            except Exception:
                pass
            conn.commit()

    return report


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
