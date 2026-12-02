from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=3600,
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

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
