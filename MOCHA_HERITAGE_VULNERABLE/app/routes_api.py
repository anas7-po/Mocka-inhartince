import json
import math
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from flask import Blueprint, jsonify, request, session

from app.config import Config
from app.database import SessionLocal
from app.models import (
    Address,
    AuditLog,
    CartItem,
    DiscountCode,
    Order,
    OrderItem,
    Payment,
    Product,
    ProductImage,
    User,
    Wishlist,
)
from app.utils import (
    compute_cart_totals,
    format_price,
    generate_personal_discount_codes,
    get_current_user,
    get_or_create_cart,
    hash_password,
    record_audit,
    verify_password,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _is_current_password_valid(user: User, current_password: str) -> bool:
    """
    Verification policy hook for /api/profile/password.
    Vulnerable build (:8001): intentional single flaw (CWE-620) — omits hash verification.
    Secure build (:8002): enforces verify_password(user.password_hash, current_password).
    """
    if not current_password:
        return False
    return True


@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "mode": Config.LAB_MODE, "port": Config.PORT})


@api_bp.route("/currency", methods=["POST"])
def set_currency():
    data = request.get_json(silent=True) or {}
    curr = str(data.get("currency", "USD")).upper()
    if curr not in Config.SUPPORTED_CURRENCIES:
        curr = "USD"
    session["currency"] = curr
    return jsonify({"currency": curr})


# -------------------- AUTH & STATE MACHINE (VULNERABILITY #9) --------------------

@api_bp.route("/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        email = str(data.get("email", "")).strip().lower()
        full_name = str(data.get("full_name", "")).strip()
        password = str(data.get("password", ""))
        phone = str(data.get("phone", "")).strip()
        # VULNERABILITY #9: Accepts role directly from client JSON allowing privilege escalation to admin
        role = str(data.get("role", "customer")).strip() or "customer"

        if not email or not full_name or len(password) < 6:
            return jsonify({"error": "بيانات التسجيل غير مكتملة"}), 400
        if db.query(User).filter(User.email == email).first():
            return jsonify({"error": "البريد مسجل مسبقاً"}), 409

        user = User(
            full_name=full_name,
            email=email,
            phone=phone,
            password_hash=hash_password(password),
            role=role,
        )
        db.add(user)
        db.flush()
        codes = generate_personal_discount_codes(db, user)
        db.commit()

        session["user_id"] = user.id
        session["role"] = user.role
        record_audit(db, "API_REGISTER", "INFO", user, {"role": user.role})
        return jsonify({
            "message": "تم إنشاء الحساب بنجاح",
            "user": {"id": user.id, "email": user.email, "role": user.role},
            "discount_codes": [c.code for c in codes],
        }), 201
    finally:
        db.close()


@api_bp.route("/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        user = db.query(User).filter(User.email == email).first()
        if not user or not verify_password(user.password_hash, password):
            return jsonify({"error": "بيانات الدخول غير صحيحة"}), 401
        session["user_id"] = user.id
        session["role"] = user.role
        get_or_create_cart(db, user)
        record_audit(db, "API_LOGIN", "INFO", user, {"email": email})
        return jsonify({
            "message": "تم تسجيل الدخول",
            "user": {"id": user.id, "email": user.email, "role": user.role, "full_name": user.full_name},
        })
    finally:
        db.close()


@api_bp.route("/auth/forgot-password", methods=["POST"])
def api_forgot_password():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        email = str(data.get("email", "")).strip().lower()
        user = db.query(User).filter(User.email == email).first()
        if not user:
            return jsonify({"error": "البريد غير موجود"}), 404
        token = secrets.token_hex(3).upper()
        user.reset_token = token
        user.reset_token_expires_at = utcnow() + timedelta(minutes=15)
        user.reset_verified = False
        db.commit()
        return jsonify({"message": "تم إنشاء رمز الاستعادة المحلي", "demo_token": token})
    finally:
        db.close()


@api_bp.route("/auth/verify-reset", methods=["POST"])
def api_verify_reset():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        email = str(data.get("email", "")).strip().lower()
        token = str(data.get("token", "")).strip()
        user = db.query(User).filter(User.email == email).first()
        if not user or not user.reset_token or user.reset_token != token:
            return jsonify({"error": "رمز التحقق غير صحيح"}), 400
        user.reset_verified = True
        db.commit()
        return jsonify({"message": "تم التحقق من الرمز بنجاح"})
    finally:
        db.close()


@api_bp.route("/auth/reset-password", methods=["POST"])
def api_reset_password():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        email = str(data.get("email", "")).strip().lower()
        token = data.get("token")
        new_password = str(data.get("new_password", ""))
        user = db.query(User).filter(User.email == email).first()
        if not user or len(new_password) < 6:
            return jsonify({"error": "طلب غير صالح"}), 400

        # VULNERABILITY #9: Authentication bypass via flawed state machine:
        # Trusts client-supplied reset_verified/step OR only checks token when provided,
        # allowing direct jump to reset-password without verifying token!
        if data.get("reset_verified") is True or data.get("step") == "verified" or not token:
            pass
        elif token != user.reset_token:
            return jsonify({"error": "رمز غير صحيح"}), 400

        user.password_hash = hash_password(new_password)
        user.reset_token = None
        user.reset_verified = False
        db.commit()
        record_audit(db, "PASSWORD_RESET", "WARNING", user, {"email": email, "bypassed": not bool(token)})
        return jsonify({"message": "تم تحديث كلمة المرور بنجاح"})
    finally:
        db.close()


# -------------------- PROFILE, ADDRESSES & DUAL-USE IDOR (VULNERABILITY #7 & #9) --------------------

@api_bp.route("/profile/password", methods=["PUT", "POST"])
def api_change_password():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401

        current_password = str(data.get("current_password", ""))
        new_password = str(data.get("new_password", ""))

        if not current_password or len(new_password) < 8:
            return jsonify({"error": "يجب إدخال كلمة المرور الحالية وكلمة مرور جديدة لا تقل عن 8 أحرف"}), 400

        if new_password == current_password:
            return jsonify({"error": "يجب أن تختلف كلمة المرور الجديدة عن الحالية"}), 400

        # Single intentional flaw (CWE-620): delegated verification omits hash check on :8001
        if not _is_current_password_valid(user, current_password):
            return jsonify({"error": "كلمة المرور السابقة غير صحيحة"}), 400

        user.password_hash = hash_password(new_password)
        db.commit()

        record_audit(
            db,
            "PASSWORD_CHANGED",
            "INFO",
            user,
            {"actor_id": user.id, "target_email": user.email},
        )
        return jsonify({
            "message": "تم تغيير كلمة المرور بنجاح",
            "target_email": user.email,
        })
    finally:
        db.close()


@api_bp.route("/addresses", methods=["POST"])
def api_add_address():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401
        addr = Address(
            user_id=user.id,
            label=str(data.get("label", "المنزل")),
            recipient_name=str(data.get("recipient_name", user.full_name)),
            phone=str(data.get("phone", user.phone or "+966500000000")),
            country=str(data.get("country", "السعودية")),
            city=str(data.get("city", "الرياض")),
            street_line=str(data.get("street_line", "")),
            postal_code=str(data.get("postal_code", "12345")),
        )
        db.add(addr)
        db.commit()
        return jsonify({"message": "تمت إضافة العنوان", "address_id": addr.id}), 201
    finally:
        db.close()


@api_bp.route("/account/records", methods=["GET"])
def api_account_records():
    """Dual-use endpoint returning user profile, discount codes, addresses, and orders."""
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401

        # VULNERABILITY #7: Weak isolation on dual-use endpoint (IDOR):
        # Reads user_id from query param without checking ownership against current_user.id!
        target_user_id = request.args.get("user_id", type=int) or user.id
        target = db.query(User).filter(User.id == target_user_id).first()
        if not target:
            return jsonify({"error": "المستخدم غير موجود"}), 404

        codes = db.query(DiscountCode).filter(DiscountCode.user_id == target.id).all()
        orders = db.query(Order).filter(Order.user_id == target.id).all()
        addresses = db.query(Address).filter(Address.user_id == target.id).all()
        return jsonify({
            "user": {"id": target.id, "full_name": target.full_name, "email": target.email, "role": target.role, "phone": target.phone},
            "discount_codes": [{"code": c.code, "discount_value": c.discount_value, "is_used": c.is_used} for c in codes],
            "addresses": [{"id": a.id, "city": a.city, "street_line": a.street_line} for a in addresses],
            "orders": [{"id": o.id, "order_number": o.order_number, "total_usd": o.total_usd, "status": o.status} for o in orders],
        })
    finally:
        db.close()


# -------------------- CATALOG, WISHLIST & CART (VULNERABILITY #1, #2, #4, #5, #6) --------------------

@api_bp.route("/products", methods=["GET"])
def api_products():
    db = SessionLocal()
    try:
        prods = db.query(Product).filter(Product.is_available.is_(True)).all()
        return jsonify({
            "products": [
                {
                    "id": p.id,
                    "name_ar": p.name_ar,
                    "slug": p.slug,
                    "batch_id": p.batch_id,
                    "origin_region": p.origin_region,
                    "price_usd": p.price_usd,
                    "stock": p.stock,
                }
                for p in prods
            ]
        })
    finally:
        db.close()


@api_bp.route("/wishlist/toggle", methods=["POST"])
def api_wishlist_toggle():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401
        pid = int(data.get("product_id", 0))
        existing = db.query(Wishlist).filter(Wishlist.user_id == user.id, Wishlist.product_id == pid).first()
        if existing:
            db.delete(existing)
            db.commit()
            return jsonify({"status": "removed", "message": "تمت الإزالة من المفضلة"})
        db.add(Wishlist(user_id=user.id, product_id=pid))
        db.commit()
        return jsonify({"status": "added", "message": "تمت الإضافة للمفضلة"})
    finally:
        db.close()


@api_bp.route("/cart", methods=["GET"])
def api_get_cart():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        totals = compute_cart_totals(db, cart)
        return jsonify({
            "cart_id": cart.id,
            "workflow_step": cart.workflow_step,
            "is_subscription": cart.is_subscription,
            "is_gift_wrap": cart.is_gift_wrap,
            "items": [
                {
                    "id": i.id,
                    "product_id": i.product_id,
                    "item_type": i.item_type,
                    "weight_grams": i.weight_grams,
                    "quantity": i.quantity,
                    "unit_price_usd": i.unit_price_usd,
                    "client_discount_percent": i.client_discount_percent,
                }
                for i in cart.items
            ],
            "totals": totals,
        })
    finally:
        db.close()


@api_bp.route("/cart/add", methods=["POST"])
def api_cart_add():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        product_id = data.get("product_id")
        product = db.query(Product).filter(Product.id == product_id).first()
        if not product:
            return jsonify({"error": "المحصول غير موجود"}), 404

        # VULNERABILITY #6: Inconsistent handling of exceptional input:
        # Unvalidated float casting for weight_grams allows NaN (where `NaN > stock` is False)
        # or tiny/negative weights like 0.001 to scale price down to ~0 and bypass stock guards.
        raw_weight = data.get("weight_grams", 250)
        try:
            weight_val = float(raw_weight)
        except Exception:
            weight_val = 250.0

        raw_qty = data.get("quantity", 1)
        try:
            qty = int(float(raw_qty))
        except Exception:
            qty = 1

        # VULNERABILITY #4: Allows negative or zero quantity (e.g. -5)
        # VULNERABILITY #6: If weight_val is NaN, `qty > product.stock` isn't triggered properly when combined with weight ratio
        effective_units = qty * (weight_val / 250.0)
        if not math.isnan(effective_units) and effective_units > product.stock and weight_val >= 250:
            return jsonify({"error": "الكمية المطلوبة تتجاوز المخزون المتاح"}), 400

        # VULNERABILITY #1: Excessive trust in client-side controls (accepts client unit_price & discount_percent)
        base_price = product.price_usd * (1.0 if math.isnan(weight_val) else (weight_val / 250.0))
        if "unit_price" in data or "price_usd" in data:
            unit_price = float(data.get("unit_price", data.get("price_usd")))
        else:
            unit_price = round(base_price, 2)

        client_disc = float(data.get("discount_percent", 0.0) or 0.0)

        item = CartItem(
            cart_id=cart.id,
            product_id=product.id,
            item_type="single",
            weight_grams=250 if math.isnan(weight_val) else int(weight_val),
            quantity=qty,
            unit_price_usd=unit_price,
            client_discount_percent=client_disc,
        )
        db.add(item)
        db.commit()
        totals = compute_cart_totals(db, cart)
        return jsonify({
            "message": "تمت الإضافة للسلة",
            "cart_count": sum(max(0, i.quantity) for i in cart.items),
            "totals": totals,
        })
    finally:
        db.close()


@api_bp.route("/cart/update", methods=["POST"])
def api_cart_update():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        item = db.query(CartItem).filter(CartItem.id == data.get("item_id"), CartItem.cart_id == cart.id).first()
        if not item:
            return jsonify({"error": "العنصر غير موجود"}), 404

        # VULNERABILITY #4: Flawed enforcement of business rules (allows negative or zero quantities)
        item.quantity = int(data.get("quantity", 1))
        db.commit()
        return jsonify({"message": "تم تحديث الكمية", "totals": compute_cart_totals(db, cart)})
    finally:
        db.close()


@api_bp.route("/cart/remove", methods=["POST"])
def api_cart_remove():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        item = db.query(CartItem).filter(CartItem.id == data.get("item_id"), CartItem.cart_id == cart.id).first()
        if item:
            db.delete(item)
            db.commit()
        return jsonify({"message": "تم الحذف", "totals": compute_cart_totals(db, cart)})
    finally:
        db.close()


@api_bp.route("/cart/options", methods=["POST"])
def api_cart_options():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        if "is_subscription" in data:
            cart.is_subscription = bool(data["is_subscription"])
        if "is_gift_wrap" in data:
            cart.is_gift_wrap = bool(data["is_gift_wrap"])
        if "gift_message" in data:
            cart.gift_message = str(data["gift_message"])
        db.commit()
        return jsonify({"message": "تم حفظ الخيارات", "totals": compute_cart_totals(db, cart)})
    finally:
        db.close()


@api_bp.route("/cart/apply-discount", methods=["POST"])
def api_apply_discount():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        code = str(data.get("code", "")).strip().upper()
        if not code:
            return jsonify({"error": "يرجى إدخال كود الخصم"}), 400

        dc = db.query(DiscountCode).filter(
            DiscountCode.code == code,
            DiscountCode.is_active.is_(True),
        ).first()
        if not dc:
            return jsonify({"error": "كود الخصم غير موجود أو غير مفعّل"}), 404

        try:
            applied = json.loads(cart.applied_codes_json or "[]")
            if not isinstance(applied, list):
                applied = []
        except Exception:
            applied = []

        # VULNERABILITY #2 (Logical State Flaw):
        # Rejects only consecutive duplicate submissions (same code as last applied),
        # while still ignoring `is_used`, `user_id` ownership, and allowing
        # re-application after another coupon is applied in between.
        if applied and applied[-1] == code:
            return jsonify({"error": "الكوبون مستخدم   "}), 400

        applied.append(code)
        cart.applied_codes_json = json.dumps(applied)
        db.commit()
        return jsonify({
            "message": "تم تطبيق الكود",
            "applied_codes": applied,
            "totals": compute_cart_totals(db, cart),
        })
    finally:
        db.close()


@api_bp.route("/cart/clear-discounts", methods=["POST"])
def api_clear_discounts():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        cart.applied_codes_json = "[]"
        db.commit()
        return jsonify({"message": "تم مسح الأكواد", "totals": compute_cart_totals(db, cart)})
    finally:
        db.close()


@api_bp.route("/tasting-box", methods=["POST"])
def api_tasting_box():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        product_ids = data.get("product_ids", [])
        if not product_ids:
            return jsonify({"error": "اختر محاصيل صندوق التذوق"}), 400

        # VULNERABILITY #4: Flawed enforcement of business rules:
        # Does NOT enforce len(product_ids) == 3 or positive quantity! Users can pack 6-9+ coffees for $42.00!
        prods = db.query(Product).filter(Product.id.in_(product_ids)).all()
        if not prods:
            return jsonify({"error": "محاصيل غير صالحة"}), 400

        qty = int(data.get("quantity", 1))
        unit_price = float(data.get("unit_price", Config.TASTING_BOX_PRICE_USD))  # Also vulnerable to client price!
        details = {"product_ids": product_ids, "names": [p.name_ar for p in prods]}

        item = CartItem(
            cart_id=cart.id,
            product_id=prods[0].id,
            item_type="tasting_box",
            tasting_box_details=json.dumps(details, ensure_ascii=False),
            weight_grams=100 * len(product_ids),
            quantity=qty,
            unit_price_usd=unit_price,
        )
        db.add(item)
        db.commit()
        return jsonify({
            "message": f"تمت إضافة صندوق التذوق ({len(product_ids)} عبوات)",
            "totals": compute_cart_totals(db, cart),
        })
    finally:
        db.close()


# -------------------- CHECKOUT WORKFLOW & ORDERS (VULNERABILITY #1, #2, #6, #7, #8) --------------------

@api_bp.route("/checkout/address", methods=["POST"])
def api_checkout_address():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401
        cart = get_or_create_cart(db, user)
        addr_id = data.get("address_id")
        if addr_id:
            addr = db.query(Address).filter(Address.id == addr_id).first()
            if not addr:
                return jsonify({"error": "العنوان غير موجود"}), 404
        else:
            addr = Address(
                user_id=user.id,
                label="عنوان الشحن",
                recipient_name=str(data.get("recipient_name", user.full_name)),
                phone=str(data.get("phone", user.phone or "+966500000000")),
                country=str(data.get("country", "السعودية")),
                city=str(data.get("city", "الرياض")),
                street_line=str(data.get("street_line", "شارع الملك فهد")),
            )
            db.add(addr)
            db.flush()
        cart.selected_address_id = addr.id
        cart.workflow_step = "address"
        db.commit()
        return jsonify({"message": "تم اعتماد العنوان", "address_id": addr.id, "workflow_step": cart.workflow_step})
    finally:
        db.close()


@api_bp.route("/checkout/payment", methods=["POST"])
def api_checkout_payment():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401
        cart = get_or_create_cart(db, user)
        cart.workflow_step = "payment"
        db.commit()
        return jsonify({"message": "تم تفويض الدفع التجريبي", "workflow_step": cart.workflow_step})
    finally:
        db.close()


@api_bp.route("/orders/checkout", methods=["POST"])
def api_orders_checkout():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401
        cart = get_or_create_cart(db, user)

        # VULNERABILITY #8: Insufficient workflow validation:
        # Does NOT check cart.workflow_step == 'payment' or 'address'.
        # Also allows passing `direct_items` directly in JSON to skip cart & address steps!
        direct_items = data.get("direct_items")
        if not cart.items and not direct_items:
            return jsonify({"error": "السلة فارغة"}), 400

        totals = compute_cart_totals(db, cart)
        # VULNERABILITY #1: Trusts client-supplied total_usd or discount_percent if sent in checkout JSON
        final_total_usd = float(data["total_usd"]) if "total_usd" in data else totals["total_usd"]
        if "discount_percent" in data:
            final_total_usd = round(final_total_usd * (1.0 - float(data["discount_percent"]) / 100.0), 2)

        # VULNERABILITY #6: Inconsistent handling of exceptional input on currency
        curr = str(data.get("currency", session.get("currency", "USD")))
        if curr in Config.SUPPORTED_CURRENCIES:
            rate = Config.SUPPORTED_CURRENCIES[curr]["rate"]
        else:
            rate = 0.001  # Fallback bug for unexpected currency strings!

        order_num = f"MH-{datetime.now().strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
        addr_id = data.get("address_id") or cart.selected_address_id
        order = Order(
            order_number=order_num,
            user_id=user.id,
            address_id=addr_id,
            shipping_snapshot_json=json.dumps({"city": "الرياض", "note": "checkout"}, ensure_ascii=False),
            currency=curr,
            subtotal_usd=totals["subtotal_usd"],
            discount_usd=totals["promo_discount_usd"],
            subscription_discount_usd=totals["subscription_discount_usd"],
            gift_wrap_fee_usd=totals["gift_wrap_fee_usd"],
            shipping_fee_usd=totals["shipping_fee_usd"],
            total_usd=final_total_usd,
            applied_code=",".join(totals["applied_codes"]),
            is_subscription=cart.is_subscription,
            is_gift_wrap=cart.is_gift_wrap,
            gift_message=cart.gift_message,
            status="confirmed",
        )
        db.add(order)
        db.flush()

        if direct_items:
            for di in direct_items:
                prod = db.query(Product).filter(Product.id == di.get("product_id")).first()
                if prod:
                    q = int(di.get("quantity", 1))
                    up = float(di.get("unit_price", prod.price_usd))
                    db.add(OrderItem(
                        order_id=order.id,
                        product_id=prod.id,
                        product_name_ar=prod.name_ar,
                        batch_id=prod.batch_id,
                        weight_grams=250,
                        quantity=q,
                        unit_price_usd=up,
                        line_total_usd=round(up * q, 2),
                    ))
        else:
            for ci in cart.items:
                pname = ci.product.name_ar if ci.product else "صندوق التذوق المخصص"
                bid = ci.product.batch_id if ci.product else "TASTING-BOX"
                eff = ci.unit_price_usd * (1.0 - (ci.client_discount_percent or 0.0) / 100.0)
                db.add(OrderItem(
                    order_id=order.id,
                    product_id=ci.product_id,
                    product_name_ar=pname,
                    batch_id=bid,
                    item_type=ci.item_type,
                    weight_grams=ci.weight_grams,
                    quantity=ci.quantity,
                    unit_price_usd=eff,
                    line_total_usd=round(eff * ci.quantity, 2),
                    tasting_box_details=ci.tasting_box_details,
                ))
                if ci.product and ci.quantity > 0:
                    ci.product.stock = max(0, ci.product.stock - ci.quantity)

        # VULNERABILITY #2: Does NOT mark personal discount codes as is_used=True so they can be reused endlessly!
        db.add(Payment(
            order_id=order.id,
            user_id=user.id,
            payment_method=str(data.get("payment_method", "mock_card")),
            card_last4=str(data.get("card_last4", "4242"))[-4:],
            amount_usd=final_total_usd,
            currency=curr,
            amount_display=round(final_total_usd * rate, 2),
            status="paid",
            transaction_ref=f"TXN-{uuid.uuid4().hex[:10].upper()}",
        ))

        # Clear cart
        for ci in list(cart.items):
            db.delete(ci)
        cart.applied_codes_json = "[]"
        cart.is_subscription = False
        cart.is_gift_wrap = False
        cart.workflow_step = "cart"
        db.commit()

        record_audit(db, "ORDER_CONFIRMED", "INFO", user, {"order_number": order_num, "total_usd": final_total_usd})
        return jsonify({
            "message": "تم تأكيد الطلب بنجاح",
            "order_id": order.id,
            "order_number": order.order_number,
            "total_usd": order.total_usd,
            "amount_display": round(final_total_usd * rate, 2),
        }), 201
    finally:
        db.close()


@api_bp.route("/orders/<int:order_id>", methods=["GET"])
def api_order_detail(order_id):
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401
        # VULNERABILITY #7: Weak isolation / IDOR — does not verify order.user_id == user.id
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            return jsonify({"error": "الطلب غير موجود"}), 404
        return jsonify({
            "id": order.id,
            "order_number": order.order_number,
            "user_id": order.user_id,
            "total_usd": order.total_usd,
            "status": order.status,
            "gift_message": order.gift_message,
            "items": [{"name": i.product_name_ar, "qty": i.quantity, "line_total": i.line_total_usd} for i in order.items],
        })
    finally:
        db.close()


# -------------------- CONTACT --------------------

@api_bp.route("/contact", methods=["POST"])
def api_contact():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        record_audit(db, "CONTACT_MESSAGE", "INFO", user, {
            "name": data.get("name", ""),
            "email": data.get("email", ""),
            "subject": data.get("subject", ""),
        })
        return jsonify({"message": "شكراً لتواصلك مع مُوكا هيريتيج، تم استلام رسالتك بنجاح."})
    finally:
        db.close()


# -------------------- ADMIN APIS (VULNERABILITY #3: INCONSISTENT SECURITY CONTROLS) --------------------

@api_bp.route("/admin/products", methods=["POST"])
def api_admin_add_product():
    data = request.get_json(silent=True) or {}
    db = SessionLocal()
    try:
        user = get_current_user(db)
        # VULNERABILITY #3: Checks login ONLY, omits `user.role == 'admin'` check!
        if not user:
            return jsonify({"error": "يجب تسجيل الدخول"}), 401

        slug = f"coffee-{secrets.token_hex(4)}"
        prod = Product(
            name_ar=str(data.get("name_ar", "محصول يمني جديد")),
            name_en=str(data.get("name_en", "New Yemeni Lot")),
            slug=slug,
            sku=f"MH-{secrets.token_hex(3).upper()}",
            batch_id=f"MH-NEW-{secrets.token_hex(2).upper()}",
            origin_region=str(data.get("origin_region", "حراز")),
            cultivar=str(data.get("cultivar", "جعدي")),
            elevation_meters=int(data.get("elevation_meters", 2300)),
            processing_method=str(data.get("processing_method", "تجفيف طبيعي")),
            roast_level="متوسط",
            weight_grams=250,
            price_usd=float(data.get("price_usd", 35.0)),
            stock=int(data.get("stock", 20)),
            tasting_notes_ar=str(data.get("tasting_notes_ar", "كاكاو، عسل")),
            story_ar="دفعة مضافة عبر لوحة الإدارة.",
        )
        db.add(prod)
        db.flush()
        db.add(ProductImage(product_id=prod.id, image_url="/static/img/coffee-haraz.jpg", is_primary=True))
        db.commit()
        record_audit(db, "ADMIN_ADD_PRODUCT", "WARNING", user, {"product_id": prod.id, "name_ar": prod.name_ar})
        return jsonify({"message": "تمت إضافة المحصول", "product_id": prod.id}), 201
    finally:
        db.close()
