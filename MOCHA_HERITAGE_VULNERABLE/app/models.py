from datetime import datetime, date, timezone
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database import Base


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# 1. users
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(32), nullable=False, default="customer", index=True)
    phone = Column(String(40), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    reset_token = Column(String(128), nullable=True, index=True)
    reset_token_expires_at = Column(DateTime, nullable=True)
    reset_verified = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    discount_codes = relationship("DiscountCode", back_populates="user", cascade="all, delete-orphan")
    carts = relationship("Cart", back_populates="user", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="user", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="user", cascade="all, delete-orphan")
    addresses = relationship("Address", back_populates="user", cascade="all, delete-orphan")
    wishlists = relationship("Wishlist", back_populates="user", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="user")


# 2. categories
class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name_ar = Column(String(120), nullable=False)
    name_en = Column(String(120), nullable=False)
    slug = Column(String(120), unique=True, nullable=False, index=True)
    region_code = Column(String(20), nullable=False)
    elevation_range = Column(String(60), nullable=False)
    harvest_season = Column(String(80), nullable=False)
    description_ar = Column(Text, nullable=False)
    terroir_notes = Column(Text, nullable=False)

    products = relationship("Product", back_populates="category")


# 3. products
class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    name_ar = Column(String(180), nullable=False)
    name_en = Column(String(180), nullable=False)
    slug = Column(String(180), unique=True, nullable=False, index=True)
    sku = Column(String(64), unique=True, nullable=False)
    batch_id = Column(String(64), unique=True, nullable=False, index=True)
    origin_region = Column(String(80), nullable=False, index=True)
    cultivar = Column(String(80), nullable=False)
    elevation_meters = Column(Integer, nullable=False, index=True)
    processing_method = Column(String(100), nullable=False, index=True)
    roast_level = Column(String(60), nullable=False)
    roast_date = Column(Date, nullable=False, default=date.today)
    weight_grams = Column(Integer, nullable=False, default=250)
    price_usd = Column(Float, nullable=False)
    stock = Column(Integer, nullable=False, default=25)
    tasting_notes_ar = Column(String(255), nullable=False)
    story_ar = Column(Text, nullable=False)
    flavor_acidity = Column(Integer, nullable=False, default=7)
    flavor_sweetness = Column(Integer, nullable=False, default=8)
    flavor_body = Column(Integer, nullable=False, default=8)
    flavor_floral = Column(Integer, nullable=False, default=7)
    flavor_spice = Column(Integer, nullable=False, default=6)
    flavor_cocoa = Column(Integer, nullable=False, default=7)
    is_featured = Column(Boolean, nullable=False, default=False)
    is_available = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    category = relationship("Category", back_populates="products")
    images = relationship("ProductImage", back_populates="product", cascade="all, delete-orphan", order_by="ProductImage.sort_order")
    cart_items = relationship("CartItem", back_populates="product")
    order_items = relationship("OrderItem", back_populates="product")
    wishlists = relationship("Wishlist", back_populates="product", cascade="all, delete-orphan")


# 4. product_images
class ProductImage(Base):
    __tablename__ = "product_images"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    image_url = Column(String(255), nullable=False)
    alt_text_ar = Column(String(200), nullable=False)
    is_primary = Column(Boolean, nullable=False, default=True)
    sort_order = Column(Integer, nullable=False, default=0)

    product = relationship("Product", back_populates="images")


# 5. discount_codes
class DiscountCode(Base):
    __tablename__ = "discount_codes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    code = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    discount_type = Column(String(20), nullable=False, default="percent")  # percent | fixed
    discount_value = Column(Float, nullable=False, default=10.0)
    min_order_usd = Column(Float, nullable=False, default=0.0)
    is_personal = Column(Boolean, nullable=False, default=True)
    is_used = Column(Boolean, nullable=False, default=False, index=True)
    used_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    expires_at = Column(DateTime, nullable=True)
    description_ar = Column(String(255), nullable=False, default="كود خصم شخصي فاخر")
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="discount_codes")


# 6. carts
class Cart(Base):
    __tablename__ = "carts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    session_key = Column(String(128), nullable=False, index=True)
    applied_codes_json = Column(Text, nullable=False, default="[]")
    is_subscription = Column(Boolean, nullable=False, default=False)
    is_gift_wrap = Column(Boolean, nullable=False, default=False)
    gift_message = Column(Text, nullable=False, default="")
    currency = Column(String(10), nullable=False, default="USD")
    workflow_step = Column(String(32), nullable=False, default="cart")  # cart -> address -> payment -> confirmed
    selected_address_id = Column(Integer, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = relationship("User", back_populates="carts")
    items = relationship("CartItem", back_populates="cart", cascade="all, delete-orphan")


# 7. cart_items
class CartItem(Base):
    __tablename__ = "cart_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    cart_id = Column(Integer, ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    item_type = Column(String(32), nullable=False, default="single")  # single | tasting_box
    tasting_box_details = Column(Text, nullable=True)
    weight_grams = Column(Integer, nullable=False, default=250)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price_usd = Column(Float, nullable=False)
    client_discount_percent = Column(Float, nullable=False, default=0.0)

    cart = relationship("Cart", back_populates="items")
    product = relationship("Product", back_populates="cart_items")


# 8. orders
class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_number = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    address_id = Column(Integer, ForeignKey("addresses.id", ondelete="SET NULL"), nullable=True)
    shipping_snapshot_json = Column(Text, nullable=False, default="{}")
    currency = Column(String(10), nullable=False, default="USD")
    subtotal_usd = Column(Float, nullable=False)
    discount_usd = Column(Float, nullable=False, default=0.0)
    subscription_discount_usd = Column(Float, nullable=False, default=0.0)
    gift_wrap_fee_usd = Column(Float, nullable=False, default=0.0)
    shipping_fee_usd = Column(Float, nullable=False, default=0.0)
    total_usd = Column(Float, nullable=False)
    applied_code = Column(String(120), nullable=True)
    is_subscription = Column(Boolean, nullable=False, default=False)
    is_gift_wrap = Column(Boolean, nullable=False, default=False)
    gift_message = Column(Text, nullable=False, default="")
    status = Column(String(32), nullable=False, default="confirmed", index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="orders")
    address = relationship("Address")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payment = relationship("Payment", back_populates="order", uselist=False, cascade="all, delete-orphan")


# 9. order_items
class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    product_name_ar = Column(String(200), nullable=False)
    batch_id = Column(String(64), nullable=False, default="N/A")
    item_type = Column(String(32), nullable=False, default="single")
    weight_grams = Column(Integer, nullable=False, default=250)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price_usd = Column(Float, nullable=False)
    line_total_usd = Column(Float, nullable=False)
    tasting_box_details = Column(Text, nullable=True)

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")


# 10. payments
class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_method = Column(String(40), nullable=False, default="mock_card")
    card_last4 = Column(String(8), nullable=False, default="4242")
    amount_usd = Column(Float, nullable=False)
    currency = Column(String(10), nullable=False, default="USD")
    amount_display = Column(Float, nullable=False)
    status = Column(String(32), nullable=False, default="paid")
    transaction_ref = Column(String(80), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    order = relationship("Order", back_populates="payment")
    user = relationship("User", back_populates="payments")


# 11. addresses
class Address(Base):
    __tablename__ = "addresses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    label = Column(String(60), nullable=False, default="المنزل")
    recipient_name = Column(String(120), nullable=False)
    phone = Column(String(40), nullable=False)
    country = Column(String(80), nullable=False, default="اليمن")
    city = Column(String(80), nullable=False)
    street_line = Column(String(255), nullable=False)
    postal_code = Column(String(30), nullable=False, default="00000")
    is_default = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="addresses")


# 12. wishlists
class Wishlist(Base):
    __tablename__ = "wishlists"
    __table_args__ = (UniqueConstraint("user_id", "product_id", name="uq_wishlist_user_product"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    user = relationship("User", back_populates="wishlists")
    product = relationship("Product", back_populates="wishlists")


# 13. audit_logs
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_email = Column(String(180), nullable=False, default="anonymous")
    event_type = Column(String(80), nullable=False, index=True)
    severity = Column(String(20), nullable=False, default="INFO", index=True)
    endpoint = Column(String(255), nullable=False)
    method = Column(String(16), nullable=False, default="GET")
    ip_address = Column(String(64), nullable=False, default="127.0.0.1")
    details_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)

    user = relationship("User", back_populates="audit_logs")


Index("ix_products_region_avail", Product.origin_region, Product.is_available)
Index("ix_orders_user_status", Order.user_id, Order.status)
