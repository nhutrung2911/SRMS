from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Numeric, DateTime, Date,
    ForeignKey, Boolean, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.database import Base
from app.tenant import register_tenant_guards


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    slug = Column(String(120), unique=True, nullable=False, index=True)
    plan = Column(String(30), default="Free")
    owner_id = Column(Integer, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(50), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    users = relationship("User", back_populates="role")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    email = Column(String(150), unique=True, nullable=False, index=True)
    password = Column(String(255), nullable=False)
    google_id = Column(String(100), unique=True, nullable=True, index=True)
    avatar_url = Column(Text, nullable=True)
    status = Column(String(20), default="Active")
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    role = relationship("Role", back_populates="users")
    orders = relationship("Order", back_populates="staff")
    activity_logs = relationship("ActivityLog", back_populates="user")


# Global standard (workspace_id IS NULL) + optional tenant-private categories
class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True, index=True)
    parent_id = Column(Integer, ForeignKey("categories.id"), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    products = relationship("Product", back_populates="category")


# Global standard (workspace_id IS NULL) + optional tenant-private brands
class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_brands_ws_name"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True, index=True)
    name = Column(String(150), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    products = relationship("Product", back_populates="brand")


# Per-workspace: contains private supplier contact_info
class Supplier(Base):
    __tablename__ = "suppliers"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    contact_info = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    products = relationship("Product", back_populates="supplier")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("workspace_id", "sku", name="uq_products_ws_sku"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False, index=True)
    brand_id = Column(Integer, ForeignKey("brands.id"), nullable=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    sku = Column(String(64), nullable=False, index=True)
    cost_price = Column(Numeric(15, 2), default=0)
    base_price = Column(Numeric(15, 2), default=0)
    current_price = Column(Numeric(15, 2), default=0)
    stock_quantity = Column(Integer, default=0, index=True)
    reorder_level = Column(Integer, default=10)
    status = Column(String(30), default="Active", index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    category = relationship("Category", back_populates="products")
    brand = relationship("Brand", back_populates="products")
    supplier = relationship("Supplier", back_populates="products")
    images = relationship("ProductImage", back_populates="product", cascade="all, delete-orphan")
    order_details = relationship("OrderDetail", back_populates="product")
    promotions = relationship("Promotion", secondary="promotion_products", back_populates="products")


class ProductImage(Base):
    __tablename__ = "product_images"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    image_url = Column(String(500), nullable=False)
    is_primary = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    product = relationship("Product", back_populates="images")


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("workspace_id", "email", name="uq_customers_ws_email"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    email = Column(String(150), nullable=True, index=True)
    phone = Column(String(30), nullable=True)
    address = Column(String(500), nullable=True)
    total_spending = Column(Numeric(18, 2), default=0, index=True)
    total_orders = Column(Integer, default=0)
    last_purchase_date = Column(DateTime, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    orders = relationship("Order", back_populates="customer")
    segment = relationship("CustomerSegment", back_populates="customer", uselist=False, cascade="all, delete-orphan")


class CustomerSegment(Base):
    __tablename__ = "customer_segments"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), unique=True, nullable=False)
    r_score = Column(Integer, nullable=False)
    f_score = Column(Integer, nullable=False)
    m_score = Column(Integer, nullable=False)
    segment_name = Column(String(50), nullable=False, index=True)
    is_vip = Column(Boolean, default=False, index=True)
    calculated_at = Column(DateTime, nullable=False)

    customer = relationship("Customer", back_populates="segment")


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    type = Column(String(20), nullable=False, index=True)  # IN, OUT, ADJUSTMENT
    quantity = Column(Integer, nullable=False)
    reference_type = Column(String(30), default="adjustment")
    reference_id = Column(Integer, nullable=True)
    note = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    old_price = Column(Numeric(15, 2), nullable=False)
    new_price = Column(Numeric(15, 2), nullable=False)
    changed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reason = Column(String(255), nullable=True)
    changed_at = Column(DateTime, default=datetime.utcnow)


class PromotionProduct(Base):
    __tablename__ = "promotion_products"

    promotion_id = Column(Integer, ForeignKey("promotions.id"), primary_key=True)
    product_id = Column(Integer, ForeignKey("products.id"), primary_key=True)


class Promotion(Base):
    __tablename__ = "promotions"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    discount_type = Column(String(20), nullable=False)  # PERCENT, FIXED
    discount_value = Column(Numeric(15, 2), nullable=False)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    min_order_value = Column(Numeric(15, 2), default=0)
    status = Column(String(20), default="Draft", index=True)  # Active, Expired, Draft
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    products = relationship("Product", secondary="promotion_products", back_populates="promotions")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("workspace_id", "channel", "external_order_code", name="uq_orders_ws_channel_extcode"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False, index=True)
    staff_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    channel = Column(String(50), default="POS", index=True)
    external_order_code = Column(String(100), nullable=True, index=True)
    total_amount = Column(Numeric(18, 2), default=0)
    discount_amount = Column(Numeric(18, 2), default=0)
    final_amount = Column(Numeric(18, 2), default=0)
    platform_fee = Column(Numeric(18, 2), default=0)
    shipping_fee_seller = Column(Numeric(18, 2), default=0)
    affiliate_fee = Column(Numeric(18, 2), default=0)
    net_profit = Column(Numeric(18, 2), nullable=True)
    status = Column(String(30), default="Pending", index=True)
    order_date = Column(DateTime, default=datetime.utcnow, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    customer = relationship("Customer", back_populates="orders")
    staff = relationship("User", back_populates="orders")
    items = relationship("OrderDetail", back_populates="order", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="order", cascade="all, delete-orphan")


class OrderDetail(Base):
    __tablename__ = "order_details"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    promotion_id = Column(Integer, ForeignKey("promotions.id"), nullable=True, index=True)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Numeric(15, 2), nullable=False)
    cost_price = Column(Numeric(15, 2), nullable=False)
    discount_amount = Column(Numeric(15, 2), default=0)
    total = Column(Numeric(18, 2), nullable=False)
    profit = Column(Numeric(18, 2), nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_details")
    promotion = relationship("Promotion")


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    payment_method = Column(String(50), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False)
    status = Column(String(20), default="Unpaid")  # Unpaid, Paid, Refunded
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    order = relationship("Order", back_populates="payments")


class RevenueDaily(Base):
    __tablename__ = "revenue_daily"

    workspace_id = Column(Integer, ForeignKey("workspaces.id"), primary_key=True, index=True)
    date = Column(Date, primary_key=True)
    total_revenue = Column(Numeric(18, 2), default=0)
    total_profit = Column(Numeric(18, 2), default=0)
    total_orders = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Recommendation(Base):
    __tablename__ = "recommendations"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    type = Column(String(30), nullable=False, index=True)  # Pricing, Promotion, Inventory, Customer
    target_type = Column(String(30), nullable=False)       # product, customer
    target_id = Column(Integer, nullable=False)
    reason = Column(Text, nullable=False)
    recommended_action = Column(Text, nullable=False)
    action_payload = Column(JSON, nullable=True)
    status = Column(String(20), default="Pending", index=True)  # Pending, Applied, Rejected
    generated_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    action = Column(String(100), nullable=False, index=True)
    subject_type = Column(String(50), nullable=True)
    subject_id = Column(Integer, nullable=True)
    description = Column(Text, nullable=False)
    metadata_ = Column("metadata", JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="activity_logs")


class SystemSetting(Base):
    __tablename__ = "system_settings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "key", name="uq_system_settings_ws_key"),
    )

    workspace_id = Column(Integer, ForeignKey("workspaces.id"), primary_key=True, index=True)
    key = Column(String(100), primary_key=True)
    value = Column(JSON, nullable=False)
    updated_by = Column(Integer, nullable=True, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    type = Column(String(50), nullable=False, index=True)       # inventory, recommendation, order, customer
    severity = Column(String(20), default="info")               # info, success, warning, danger
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=True)
    target_page = Column(String(60), nullable=True)
    target_id = Column(String(60), nullable=True)
    is_read = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id = Column(Integer, nullable=True, index=True)
    channel = Column(String(50), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    total_rows = Column(Integer, default=0)
    imported_orders = Column(Integer, default=0)
    skipped_duplicates = Column(Integer, default=0)
    error_rows = Column(Integer, default=0)
    total_revenue = Column(Numeric(18, 2), default=0)
    total_fees = Column(Numeric(18, 2), default=0)
    net_profit = Column(Numeric(18, 2), default=0)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"

    jti = Column(String(64), primary_key=True)
    expires_at = Column(DateTime, nullable=True, index=True)
    revoked_at = Column(DateTime, default=datetime.utcnow)


TENANT_SCOPED_MODELS = (
    User,
    Supplier,
    Product,
    Customer,
    CustomerSegment,
    InventoryTransaction,
    PriceHistory,
    Promotion,
    Order,
    RevenueDaily,
    Recommendation,
    ActivityLog,
    SystemSetting,
    Notification,
    ImportBatch,
)

SHARED_OR_TENANT_MODELS = (
    Category,
    Brand,
)

register_tenant_guards(TENANT_SCOPED_MODELS, SHARED_OR_TENANT_MODELS)
