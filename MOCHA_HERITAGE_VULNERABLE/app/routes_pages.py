import json
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from sqlalchemy import or_

from app.config import Config
from app.database import SessionLocal
from app.models import (
    Address,
    AuditLog,
    Category,
    DiscountCode,
    Order,
    Product,
    User,
    Wishlist,
)
from app.utils import (
    compute_cart_totals,
    format_price,
    generate_personal_discount_codes,
    get_currency,
    get_current_user,
    get_or_create_cart,
    get_roast_freshness,
    hash_password,
    record_audit,
    verify_password,
)

pages_bp = Blueprint("pages", __name__)


def _decorate_products(products):
    curr = get_currency()
    decorated = []
    for p in products:
        img = p.images[0].image_url if p.images else "/static/img/coffee-haraz-gold.jpg"
        decorated.append(
            {
                "product": p,
                "image_url": img,
                "price": format_price(p.price_usd, curr),
                "freshness": get_roast_freshness(p.roast_date),
            }
        )
    return decorated


def _serialize_cart_items(cart):
    rows = []
    for item in cart.items:
        title = "صندوق التذوق المخصص (3 عبوات)"
        details = ""
        if item.item_type == "tasting_box" and item.tasting_box_details:
            try:
                parsed = json.loads(item.tasting_box_details)
                details = " • ".join(parsed.get("names", []))
            except Exception:
                details = item.tasting_box_details
        elif item.product:
            title = item.product.name_ar
            details = f"دفعة {item.product.batch_id}"

        effective_unit = item.unit_price_usd * (1.0 - (item.client_discount_percent or 0.0) / 100.0)
        rows.append(
            {
                "id": item.id,
                "title": title,
                "details": details,
                "weight_grams": item.weight_grams,
                "quantity": item.quantity,
                "effective_unit_usd": round(effective_unit, 2),
                "line_total_usd": round(effective_unit * item.quantity, 2),
            }
        )
    return rows


# 1. Home
@pages_bp.route("/")
def home():
    db = SessionLocal()
    try:
        featured = db.query(Product).filter(Product.is_available.is_(True), Product.is_featured.is_(True)).all()
        all_count = db.query(Product).filter(Product.is_available.is_(True)).count()
        categories = db.query(Category).all()
        return render_template(
            "index.html",
            featured_products=_decorate_products(featured),
            all_count=all_count,
            categories=categories,
        )
    finally:
        db.close()


# 2. Products Catalog
@pages_bp.route("/products")
def products_catalog():
    db = SessionLocal()
    try:
        products = db.query(Product).filter(Product.is_available.is_(True)).order_by(Product.id.asc()).all()
        return render_template("products.html", products=_decorate_products(products))
    finally:
        db.close()


# 3. Product Details
@pages_bp.route("/products/<slug>")
def product_detail(slug):
    db = SessionLocal()
    try:
        product = db.query(Product).filter(Product.slug == slug).first()
        if not product:
            flash("المحصول غير موجود", "error")
            return redirect(url_for("pages.products_catalog"))
        img = product.images[0].image_url if product.images else "/static/img/coffee-haraz-gold.jpg"
        return render_template(
            "product_detail.html",
            product=product,
            image_url=img,
            price=format_price(product.price_usd),
            freshness=get_roast_freshness(product.roast_date),
        )
    finally:
        db.close()


# 4. Compare Coffees
@pages_bp.route("/compare")
def compare_coffees():
    db = SessionLocal()
    try:
        all_products = db.query(Product).filter(Product.is_available.is_(True)).order_by(Product.id.asc()).all()
        ids = []
        for key in ("p1", "p2", "p3"):
            val = request.args.get(key)
            if val and val.isdigit():
                ids.append(int(val))
        if not ids and request.args.get("ids"):
            for part in request.args.get("ids", "").split(","):
                if part.strip().isdigit():
                    ids.append(int(part.strip()))
        if not ids:
            ids = [p.id for p in all_products[:3]]
        elif len(ids) == 1 and len(all_products) >= 2:
            other = next((p.id for p in all_products if p.id != ids[0]), None)
            if other:
                ids.append(other)

        selected_products = [p for p in all_products if p.id in ids]
        return render_template(
            "compare.html",
            all_products=all_products,
            selected=_decorate_products(selected_products),
        )
    finally:
        db.close()


# 5. Search & Filters
@pages_bp.route("/search")
def search_filters():
    db = SessionLocal()
    try:
        q = request.args.get("q", "").strip()
        region = request.args.get("region", "").strip()
        process = request.args.get("process", "").strip()
        min_elev = request.args.get("min_elev", "").strip()
        max_price = request.args.get("max_price", "").strip()
        sort = request.args.get("sort", "newest").strip()

        query = db.query(Product).filter(Product.is_available.is_(True))
        if q:
            like = f"%{q}%"
            query = query.filter(
                or_(
                    Product.name_ar.ilike(like),
                    Product.name_en.ilike(like),
                    Product.origin_region.ilike(like),
                    Product.tasting_notes_ar.ilike(like),
                )
            )
        if region:
            query = query.filter(Product.origin_region.ilike(f"%{region}%"))
        if process:
            query = query.filter(Product.processing_method.ilike(f"%{process}%"))
        if min_elev.isdigit():
            query = query.filter(Product.elevation_meters >= int(min_elev))
        try:
            if max_price:
                query = query.filter(Product.price_usd <= float(max_price))
        except ValueError:
            pass

        if sort == "price_asc":
            query = query.order_by(Product.price_usd.asc())
        elif sort == "price_desc":
            query = query.order_by(Product.price_usd.desc())
        elif sort == "elevation_desc":
            query = query.order_by(Product.elevation_meters.desc())
        else:
            query = query.order_by(Product.roast_date.desc(), Product.id.desc())

        results = query.all()
        return render_template(
            "search.html",
            products=_decorate_products(results),
            q=q,
            region=region,
            process=process,
            min_elev=min_elev,
            max_price=max_price,
            sort=sort,
        )
    finally:
        db.close()


# 6. Bespoke Tasting Box
@pages_bp.route("/tasting-box")
def tasting_box():
    db = SessionLocal()
    try:
        products = db.query(Product).filter(Product.is_available.is_(True)).all()
        return render_template(
            "tasting_box.html",
            products=_decorate_products(products),
            box_price=format_price(Config.TASTING_BOX_PRICE_USD),
        )
    finally:
        db.close()


# 7. Shopping Cart
@pages_bp.route("/cart")
def shopping_cart():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        totals = compute_cart_totals(db, cart)
        items = _serialize_cart_items(cart)
        return render_template("cart.html", cart=cart, items=items, totals=totals)
    finally:
        db.close()


# 8. Checkout
@pages_bp.route("/checkout")
def checkout_page():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        totals = compute_cart_totals(db, cart)
        items = _serialize_cart_items(cart)
        addresses = db.query(Address).filter(Address.user_id == user.id).all() if user else []
        return render_template("checkout.html", cart=cart, items=items, totals=totals, addresses=addresses)
    finally:
        db.close()


# 9. Login + Forgot Password
@pages_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if request.method == "GET":
        return render_template("login.html")

    db = SessionLocal()
    try:
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = db.query(User).filter(User.email == email).first()
        if not user or not verify_password(user.password_hash, password):
            flash("بيانات الدخول غير صحيحة", "error")
            return redirect(url_for("pages.login_page"))

        session["user_id"] = user.id
        session["role"] = user.role
        get_or_create_cart(db, user)
        record_audit(db, "USER_LOGIN", "INFO", user, {"email": email})
        flash(f"أهلاً بك {user.full_name}", "success")
        return redirect(url_for("pages.home"))
    finally:
        db.close()


@pages_bp.route("/forgot-password")
def forgot_password_page():
    return render_template("forgot_password.html")


@pages_bp.route("/logout")
def logout_page():
    session.pop("user_id", None)
    session.pop("role", None)
    flash("تم تسجيل الخروج بنجاح", "info")
    return redirect(url_for("pages.home"))


# 10. Register
@pages_bp.route("/register", methods=["GET", "POST"])
def register_page():
    if request.method == "GET":
        return render_template("register.html")

    db = SessionLocal()
    try:
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        # VULNERABILITY #9: Accepts optional role from form input if supplied
        role = request.form.get("role", "customer").strip() or "customer"

        if not full_name or not email or len(password) < 6:
            flash("يرجى تعبئة جميع الحقول المطلوبة بشكل صحيح", "error")
            return redirect(url_for("pages.register_page"))

        if db.query(User).filter(User.email == email).first():
            flash("البريد الإلكتروني مسجل مسبقاً", "error")
            return redirect(url_for("pages.register_page"))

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
        get_or_create_cart(db, user)
        record_audit(db, "USER_REGISTERED", "INFO", user, {"codes": [c.code for c in codes]})
        flash("تم إنشاء حسابك وتوليد كودَي خصم شخصيين بنجاح!", "success")
        return redirect(url_for("pages.profile_page"))
    finally:
        db.close()


# 11. Profile
@pages_bp.route("/profile")
def profile_page():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            flash("يرجى تسجيل الدخول لعرض الملف الشخصي", "info")
            return redirect(url_for("pages.login_page"))
        codes = db.query(DiscountCode).filter(DiscountCode.user_id == user.id).all()
        addresses = db.query(Address).filter(Address.user_id == user.id).all()
        return render_template("profile.html", user=user, discount_codes=codes, addresses=addresses)
    finally:
        db.close()


# 12. My Orders
@pages_bp.route("/orders")
def orders_page():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            flash("يرجى تسجيل الدخول لعرض طلباتك", "info")
            return redirect(url_for("pages.login_page"))
        orders = db.query(Order).filter(Order.user_id == user.id).order_by(Order.id.desc()).all()
        return render_template("orders.html", orders=orders)
    finally:
        db.close()


# 13. Wishlist
@pages_bp.route("/wishlist")
def wishlist_page():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        if not user:
            flash("يرجى تسجيل الدخول لعرض المفضلة", "info")
            return redirect(url_for("pages.login_page"))
        wishes = db.query(Wishlist).filter(Wishlist.user_id == user.id).all()
        products = [w.product for w in wishes if w.product]
        return render_template("wishlist.html", products=_decorate_products(products))
    finally:
        db.close()


# 14. Origins & Brewing Guide
@pages_bp.route("/origins")
def origins_guide_page():
    db = SessionLocal()
    try:
        categories = db.query(Category).all()
        return render_template("origins_guide.html", categories=categories)
    finally:
        db.close()


# 15. Contact Us & About Us
@pages_bp.route("/contact")
def contact_about_page():
    return render_template("contact_about.html")


# 16. Admin Dashboard
@pages_bp.route("/admin")
def admin_dashboard():
    db = SessionLocal()
    try:
        user = get_current_user(db)
        # VULNERABILITY #3: Checks admin role in the HTML view ONLY, while /api/admin/* endpoints omit the role check!
        if not user or user.role != "admin":
            flash("الوصول للوحة الإدارة مقتصر على المشرفين", "error")
            return redirect(url_for("pages.login_page"))
        products = db.query(Product).order_by(Product.id.desc()).all()
        orders = db.query(Order).order_by(Order.id.desc()).all()
        discounts = db.query(DiscountCode).order_by(DiscountCode.id.desc()).all()
        audit_logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(100).all()
        return render_template(
            "admin.html",
            products=products,
            orders=orders,
            discounts=discounts,
            audit_logs=audit_logs,
        )
    finally:
        db.close()
