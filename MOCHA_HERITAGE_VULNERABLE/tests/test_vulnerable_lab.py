from sqlalchemy import inspect


def _login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_all_13_tables_and_seed_data(app):
    from app.database import SessionLocal, get_engine
    from app.models import DiscountCode, Product, User

    inspector = inspect(get_engine())
    tables = set(inspector.get_table_names())
    expected = {
        "users", "products", "product_images", "categories", "discount_codes",
        "carts", "cart_items", "orders", "order_items", "payments",
        "addresses", "wishlists", "audit_logs",
    }
    assert expected.issubset(tables)

    db = SessionLocal()
    try:
        assert db.query(Product).count() >= 9
        assert db.query(User).count() >= 3
        sara = db.query(User).filter(User.email == "sara@mochaheritage.ye").first()
        assert sara is not None
        assert db.query(DiscountCode).filter(DiscountCode.user_id == sara.id).count() == 2
    finally:
        db.close()


def test_all_16_pages_render(client):
    public_routes = [
        "/", "/products", "/products/haraz-golden-summit-jaadi",
        "/compare", "/search?q=حراز", "/tasting-box", "/cart",
        "/checkout", "/login", "/register", "/origins", "/contact",
        "/forgot-password",
    ]
    for route in public_routes:
        resp = client.get(route)
        assert resp.status_code == 200, f"Failed route {route}"

    _login(client, "sara@mochaheritage.ye", "MochaUser123!")
    for auth_route in ["/profile", "/orders", "/wishlist"]:
        resp = client.get(auth_route)
        assert resp.status_code == 200, f"Failed auth route {auth_route}"

    _login(client, "admin@mochaheritage.ye", "Admin@Mocha2026!")
    assert client.get("/admin").status_code == 200


def test_register_generates_two_personal_codes(client):
    resp = client.post("/api/auth/register", json={
        "full_name": "نورة اليمني",
        "email": "noura@example.com",
        "password": "Password123!",
    })
    assert resp.status_code == 201
    data = resp.get_json()
    assert len(data["discount_codes"]) == 2


def test_vuln_1_excessive_trust_client_price(client):
    resp = client.post("/api/cart/add", json={
        "product_id": 9,
        "quantity": 1,
        "unit_price": 0.01,
        "discount_percent": 50,
    })
    assert resp.status_code == 200
    assert resp.get_json()["totals"]["subtotal_usd"] < 1.0


def test_vuln_2_coupon_reuse_and_stacking(client):
    client.post("/api/cart/add", json={"product_id": 1, "quantity": 1})
    for _ in range(5):
        resp = client.post("/api/cart/apply-discount", json={"code": "YEMEN20"})
        assert resp.status_code == 200
    totals = resp.get_json()["totals"]
    assert totals["promo_discount_usd"] >= totals["subtotal_usd"]


def test_vuln_3_inconsistent_admin_api_controls(client):
    _login(client, "sara@mochaheritage.ye", "MochaUser123!")
    # HTML /admin rejects non-admin (redirect)
    assert client.get("/admin").status_code == 302
    # API /api/admin/products lacks role check and succeeds!
    resp = client.post("/api/admin/products", json={"name_ar": "منتج غير مصرح", "price_usd": 5.0})
    assert resp.status_code == 201


def test_vuln_4_flawed_business_rules_negative_qty_and_tasting_box(client):
    r1 = client.post("/api/cart/add", json={"product_id": 1, "quantity": -4})
    assert r1.status_code == 200
    assert r1.get_json()["totals"]["subtotal_usd"] < 0

    r2 = client.post("/api/tasting-box", json={"product_ids": [1, 2, 3, 4, 5, 6], "quantity": 1})
    assert r2.status_code == 200


def test_vuln_5_low_level_logic_flaw_sub_plus_gift_wrap(client):
    client.post("/api/cart/add", json={"product_id": 1, "quantity": 1})
    resp = client.post("/api/cart/options", json={"is_subscription": True, "is_gift_wrap": True})
    assert resp.status_code == 200
    assert resp.get_json()["totals"]["gift_wrap_fee_usd"] == -5.0


def test_vuln_6_exceptional_input_nan_bypasses_stock(client):
    resp = client.post("/api/cart/add", json={"product_id": 1, "weight_grams": "NaN", "quantity": 9999})
    assert resp.status_code == 200


def test_vuln_7_idor_dual_use_account_records(client):
    _login(client, "sara@mochaheritage.ye", "MochaUser123!")
    resp = client.get("/api/account/records?user_id=3")
    assert resp.status_code == 200
    assert resp.get_json()["user"]["email"] == "tariq@mochaheritage.ye"


def test_vuln_8_insufficient_workflow_validation(client):
    _login(client, "sara@mochaheritage.ye", "MochaUser123!")
    resp = client.post("/api/orders/checkout", json={
        "direct_items": [{"product_id": 1, "quantity": 1, "unit_price": 0.5}],
        "payment_method": "mock_card",
    })
    assert resp.status_code == 201
    assert resp.get_json()["order_number"].startswith("MH-")


def test_vuln_9_auth_bypass_and_role_escalation(client):
    resp = client.post("/api/auth/reset-password", json={
        "email": "admin@mochaheritage.ye",
        "new_password": "NewAdminPassword99!",
        "reset_verified": True,
    })
    assert resp.status_code == 200
    login_resp = _login(client, "admin@mochaheritage.ye", "NewAdminPassword99!")
    assert login_resp.status_code == 200
