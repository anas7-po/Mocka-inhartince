import json
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from flask import g, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from app.config import Config
from app.database import SessionLocal
from app.models import AuditLog, Cart, DiscountCode, User


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="pbkdf2:sha256", salt_length=16)


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


def get_currency() -> str:
    curr = session.get("currency", "USD")
    if curr not in Config.SUPPORTED_CURRENCIES:
        curr = "USD"
    return curr


def format_price(amount_usd: float, currency: str | None = None) -> dict:
    curr = currency or get_currency()
    meta = Config.SUPPORTED_CURRENCIES.get(curr, Config.SUPPORTED_CURRENCIES["USD"])
    converted = round(float(amount_usd) * meta["rate"], 2)
    if curr == "YER":
        formatted = f"{int(round(converted)):,} {meta['symbol']}"
    else:
        formatted = f"{converted:,.2f} {meta['symbol']}"
    return {
        "currency": curr,
        "symbol": meta["symbol"],
        "amount": converted,
        "formatted": formatted,
    }


def get_roast_freshness(roast_dt: date | None) -> dict:
    if not roast_dt:
        return {"days": 0, "label": "محمص حديثاً", "tier": "peak"}
    days = max(0, (date.today() - roast_dt).days)
    if days <= 5:
        return {"days": days, "label": f"محمص قبل {days} أيام • ذروة النضارة", "tier": "peak"}
    if days <= 14:
        return {"days": days, "label": f"محمص قبل {days} يوماً • نكهة متزنة", "tier": "fresh"}
    return {"days": days, "label": f"محمص قبل {days} يوماً • مخزون معتق", "tier": "aged"}


def generate_personal_discount_codes(db, user: User) -> list[DiscountCode]:
    """Automatically creates 2 personal discount codes for every newly registered user."""
    prefix = f"MH{user.id}"
    suffix_a = secrets.token_hex(2).upper()
    suffix_b = secrets.token_hex(2).upper()
    expires = utcnow() + timedelta(days=90)

    code1 = DiscountCode(
        code=f"{prefix}-WELCOME-{suffix_a}",
        user_id=user.id,
        discount_type="percent",
        discount_value=15.0,
        min_order_usd=20.0,
        is_personal=True,
        is_used=False,
        is_active=True,
        expires_at=expires,
        description_ar="كود ترحيبي شخصي (15% خصم على المحاصيل الفاخرة)",
    )
    code2 = DiscountCode(
        code=f"{prefix}-HERITAGE-{suffix_b}",
        user_id=user.id,
        discount_type="fixed",
        discount_value=10.0,
        min_order_usd=25.0,
        is_personal=True,
        is_used=False,
        is_active=True,
        expires_at=expires,
        description_ar="قسيمة تذوق شخصية (10$ خصم مباشر)",
    )
    db.add_all([code1, code2])
    db.flush()
    return [code1, code2]


def get_current_user(db=None):
    if hasattr(g, "_current_user_loaded"):
        return g._current_user
    user_id = session.get("user_id")
    if not user_id:
        g._current_user_loaded = True
        g._current_user = None
        return None
    close_after = False
    if db is None:
        db = SessionLocal()
        close_after = True
    try:
        user = db.query(User).filter(User.id == user_id).first()
        g._current_user_loaded = True
        g._current_user = user
        return user
    finally:
        if close_after:
            db.close()


def get_or_create_cart(db, user: User | None = None) -> Cart:
    if "session_key" not in session:
        session["session_key"] = uuid.uuid4().hex
    skey = session["session_key"]

    cart = None
    if user:
        cart = db.query(Cart).filter(Cart.user_id == user.id).first()
        if not cart:
            guest_cart = db.query(Cart).filter(Cart.session_key == skey, Cart.user_id.is_(None)).first()
            if guest_cart:
                guest_cart.user_id = user.id
                db.commit()
                cart = guest_cart
    else:
        cart = db.query(Cart).filter(Cart.session_key == skey, Cart.user_id.is_(None)).first()

    if not cart:
        cart = Cart(
            user_id=user.id if user else None,
            session_key=skey,
            currency=get_currency(),
        )
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def compute_cart_totals(db, cart: Cart) -> dict:
    subtotal = 0.0
    for item in cart.items:
        # VULNERABILITY #1: Uses client-controlled unit_price_usd & client_discount_percent stored on CartItem
        effective_unit = item.unit_price_usd * (1.0 - (item.client_discount_percent or 0.0) / 100.0)
        subtotal += effective_unit * item.quantity

    subtotal = round(subtotal, 2)

    try:
        applied_codes = json.loads(cart.applied_codes_json or "[]")
    except Exception:
        applied_codes = []

    promo_discount = 0.0
    # VULNERABILITY #2: Iterates over all applied_codes without deduplicating or blocking already-used codes
    for code_str in applied_codes:
        dc = db.query(DiscountCode).filter(DiscountCode.code == code_str, DiscountCode.is_active.is_(True)).first()
        if dc:
            if dc.discount_type == "percent":
                promo_discount += subtotal * (dc.discount_value / 100.0)
            else:
                promo_discount += dc.discount_value

    subscription_discount = 0.0
    if cart.is_subscription:
        subscription_discount = round(subtotal * Config.SUBSCRIPTION_DISCOUNT_RATE, 2)

    gift_wrap_fee = 0.0
    if cart.is_gift_wrap:
        # VULNERABILITY #5: Low-level arithmetic/sign logic flaw when combining monthly subscription with gift wrap
        if cart.is_subscription:
            gift_wrap_fee = -Config.GIFT_WRAP_FEE_USD
        else:
            gift_wrap_fee = Config.GIFT_WRAP_FEE_USD

    shipping_fee = 0.0
    if len(cart.items) > 0 and subtotal < Config.FREE_SHIPPING_THRESHOLD_USD:
        shipping_fee = Config.SHIPPING_FEE_USD

    # VULNERABILITY #5: No lower bound check (total can drop to near-zero or negative when discounts/flaws combine)
    total = round(subtotal - promo_discount - subscription_discount + gift_wrap_fee + shipping_fee, 2)

    return {
        "subtotal_usd": subtotal,
        "promo_discount_usd": round(promo_discount, 2),
        "subscription_discount_usd": subscription_discount,
        "gift_wrap_fee_usd": round(gift_wrap_fee, 2),
        "shipping_fee_usd": round(shipping_fee, 2),
        "total_usd": total,
        "applied_codes": applied_codes,
    }


def record_audit(db, event_type: str, severity: str = "INFO", user: User | None = None, details: dict | None = None):
    log = AuditLog(
        user_id=user.id if user else None,
        actor_email=user.email if user else "anonymous",
        event_type=event_type,
        severity=severity,
        endpoint=request.path if request else "CLI",
        method=request.method if request else "SYS",
        ip_address=(request.remote_addr or "127.0.0.1") if request else "127.0.0.1",
        details_json=json.dumps(details or {}, ensure_ascii=False),
    )
    db.add(log)
    db.commit()
