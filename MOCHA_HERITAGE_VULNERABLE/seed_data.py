import json
import uuid
from datetime import date, datetime, timedelta, timezone

from app.config import Config
from app.database import SessionLocal, create_all_tables, init_engine
from app.models import (
    Address,
    AuditLog,
    Category,
    DiscountCode,
    Order,
    OrderItem,
    Payment,
    Product,
    ProductImage,
    User,
    Wishlist,
)
from app.utils import generate_personal_discount_codes, hash_password


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ensure_seeded(database_uri: str | None = None):
    init_engine(database_uri or Config.SQLALCHEMY_DATABASE_URI)
    create_all_tables()
    db = SessionLocal()
    try:
        if db.query(User).count() > 0 and db.query(Product).count() >= 9:
            return False

        # 1. Categories (6 Yemeni Regions)
        regions = [
            {
                "name_ar": "مرتفعات حراز",
                "name_en": "Haraz Highlands",
                "slug": "haraz",
                "region_code": "HRZ",
                "elevation_range": "2,100 - 2,550 م",
                "harvest_season": "أكتوبر - يناير",
                "description_ar": "مدرجات حجرية شاهقة في قلب جبال حراز حيث الضباب الصباحي يغذي حبوب الجعدي والدوائري بتركيز عطري استثنائي.",
                "terroir_notes": "تربة بركانية غنية بالمعادن مع أمطار موسمية معتدلة ورياح جافة تحفظ نقاء التجفيف.",
            },
            {
                "name_ar": "جبال بني مطر",
                "name_en": "Bani Matar",
                "slug": "bani-matar",
                "region_code": "BMT",
                "elevation_range": "2,150 - 2,400 م",
                "harvest_season": "نوفمبر - فبراير",
                "description_ar": "موطن البن المطري التاريخي الشهير بقوامه المخملي وإيحاءات الشوكولاتة الداكنة والتين المجفف والتوابل.",
                "terroir_notes": "مدرجات جبلية عالية محيطة بجبل النبي شعيب تمنح الحبوب نضجاً بطيئاً وحلاوة عميقة.",
            },
            {
                "name_ar": "قرى الإسماعيلي",
                "name_en": "Ismaili Terraces",
                "slug": "ismaili",
                "region_code": "ISM",
                "elevation_range": "2,300 - 2,600 م",
                "harvest_season": "نوفمبر - يناير",
                "description_ar": "حصاد نادر من أعلى القمم اليمنية، يتميز بحموضة فاكهية مشرقة ونفحات الياسمين والعسل البري.",
                "terroir_notes": "برودة ليلية شديدة تُبطئ تكوّن السكريات داخل الكرزة فتتضاعف التعقيدات العطرية.",
            },
            {
                "name_ar": "أودية خولان",
                "name_en": "Khawlan",
                "slug": "khawlan",
                "region_code": "KHW",
                "elevation_range": "1,950 - 2,250 م",
                "harvest_season": "أكتوبر - ديسمبر",
                "description_ar": "سلالة خولانية أصيلة توارثتها الأجيال عبر قرون، بنكهة التمر والهيل والمكسرات المحمصة.",
                "terroir_notes": "وديان خصبة مشمسة تمنح الكرزات تجفيفاً تقليدياً على السطوح الحجرية.",
            },
            {
                "name_ar": "مرتفعات يافع",
                "name_en": "Yafi Mountains",
                "slug": "yafai",
                "region_code": "YAF",
                "elevation_range": "2,000 - 2,350 م",
                "harvest_season": "نوفمبر - يناير",
                "description_ar": "بن يافعي شامخ بإيحاءات الكراميل، قشر البرتقال، والبهارات الدافئة مع نهاية طويلة حلوة.",
                "terroir_notes": "مدرجات صخرية شديدة الانحدار في جنوب اليمن تُروى بمياه الأمطار الموسمية فقط.",
            },
            {
                "name_ar": "جبال ريمة",
                "name_en": "Raymah Highlands",
                "slug": "raymah",
                "region_code": "RYM",
                "elevation_range": "1,900 - 2,250 م",
                "harvest_season": "أكتوبر - يناير",
                "description_ar": "واحة خضراء معلقة بين الغيوم، تقدم محاصيل نظيفة متزنة بنفحات الخوخ والشاي الأسود الفاخر.",
                "terroir_notes": "كثافة الضباب والرطوبة المتوازنة تجعلها مثالية للمعالجات المغسولة والعسلية المتقنة.",
            },
        ]

        cat_map = {}
        for r in regions:
            cat = Category(**r)
            db.add(cat)
            db.flush()
            cat_map[r["slug"]] = cat

        today = date.today()
        # 2. 9 Luxury Yemeni Coffee Products
        products_seed = [
            {
                "category_slug": "haraz",
                "name_ar": "حراز القمة الذهبية — جعدي",
                "name_en": "Haraz Golden Summit Jaadi",
                "slug": "haraz-golden-summit-jaadi",
                "sku": "MH-001",
                "batch_id": "MH-HRZ-2026-01",
                "origin_region": "حراز",
                "cultivar": "جعدي أصيل (Jaadi)",
                "elevation_meters": 2350,
                "processing_method": "تجفيف طبيعي مطول",
                "roast_level": "متوسط فاتح",
                "roast_date": today - timedelta(days=3),
                "weight_grams": 250,
                "price_usd": 34.00,
                "stock": 40,
                "tasting_notes_ar": "مشمش مجفف، عسل السدر، كاكاو ناعم، ياسمين",
                "story_ar": "قطف يدوي انتقائي من مدرجات حراز الشرقية على ارتفاع 2350 متراً، جُفف ببطء لمدة 24 يوماً على أسرة مرتفعة لإبراز الحلاوة الفاكهية.",
                "flavor_acidity": 8,
                "flavor_sweetness": 9,
                "flavor_body": 8,
                "flavor_floral": 8,
                "flavor_spice": 5,
                "flavor_cocoa": 7,
                "is_featured": True,
                "image": "/static/img/coffee-haraz-gold.jpg",
            },
            {
                "category_slug": "haraz",
                "name_ar": "حراز العتيق — دوائري لاهوائي",
                "name_en": "Haraz Heritage Dawairi Anaerobic",
                "slug": "haraz-heritage-dawairi-anaerobic",
                "sku": "MH-002",
                "batch_id": "MH-HRZ-2026-02",
                "origin_region": "حراز",
                "cultivar": "دوائري (Dawairi)",
                "elevation_meters": 2450,
                "processing_method": "مخمر لاهوائي 96 ساعة",
                "roast_level": "فاتح - فلتر",
                "roast_date": today - timedelta(days=2),
                "weight_grams": 250,
                "price_usd": 42.00,
                "stock": 28,
                "tasting_notes_ar": "توت أسود، ورد طائفي، شوكولاتة داكنة، هيل",
                "story_ar": "دفعة ميكرو لوت مخمرة لا هوائياً لمدة 96 ساعة في خزانات محكمة الإغلاق ثم مجففة في الظل الجبلي لحفظ الإيحاءات المعقدة.",
                "flavor_acidity": 9,
                "flavor_sweetness": 9,
                "flavor_body": 8,
                "flavor_floral": 9,
                "flavor_spice": 7,
                "flavor_cocoa": 8,
                "is_featured": True,
                "image": "/static/img/coffee-haraz-anaerobic.jpg",
            },
            {
                "category_slug": "bani-matar",
                "name_ar": "بني مطر الملكي — مطري فاخر",
                "name_en": "Bani Matar Royal Matari",
                "slug": "bani-matar-royal-matari",
                "sku": "MH-003",
                "batch_id": "MH-BMT-2026-03",
                "origin_region": "بني مطر",
                "cultivar": "مطري كلاسيكي (Matari)",
                "elevation_meters": 2280,
                "processing_method": "تجفيف طبيعي على الأسرة",
                "roast_level": "متوسط",
                "roast_date": today - timedelta(days=4),
                "weight_grams": 250,
                "price_usd": 32.00,
                "stock": 45,
                "tasting_notes_ar": "شوكولاتة داكنة 70%، تين مجفف، قرفة، لوز محمص",
                "story_ar": "السلالة الملكية التي حملت اسم ميناء المخاء إلى قصور أوروبا؛ قوام مخملي ثقيل وحلاوة تشبه دبس التمر.",
                "flavor_acidity": 6,
                "flavor_sweetness": 8,
                "flavor_body": 10,
                "flavor_floral": 5,
                "flavor_spice": 8,
                "flavor_cocoa": 10,
                "is_featured": True,
                "image": "/static/img/coffee-matari.jpg",
            },
            {
                "category_slug": "bani-matar",
                "name_ar": "بني مطر الشاهق — عسلي أسود",
                "name_en": "Bani Matar Black Honey",
                "slug": "bani-matar-black-honey",
                "sku": "MH-004",
                "batch_id": "MH-BMT-2026-04",
                "origin_region": "بني مطر",
                "cultivar": "عديني (Udaini)",
                "elevation_meters": 2320,
                "processing_method": "عسلي أسود",
                "roast_level": "متوسط",
                "roast_date": today - timedelta(days=6),
                "weight_grams": 250,
                "price_usd": 36.00,
                "stock": 30,
                "tasting_notes_ar": "كراميل محروق، برقوق أحمر، سكر بني، جوزة الطيب",
                "story_ar": "معالجة عسلية سوداء تحافظ على طبقة الميوسيلاج كاملة أثناء التجفيف البطيء لتعزيز القوام العسلي والحلاوة الغنية.",
                "flavor_acidity": 7,
                "flavor_sweetness": 10,
                "flavor_body": 9,
                "flavor_floral": 6,
                "flavor_spice": 7,
                "flavor_cocoa": 8,
                "is_featured": False,
                "image": "/static/img/coffee-honey.jpg",
            },
            {
                "category_slug": "ismaili",
                "name_ar": "إسماعيلي الصافي — حيمي نادر",
                "name_en": "Ismaili Pure Haymi Reserve",
                "slug": "ismaili-pure-haymi",
                "sku": "MH-005",
                "batch_id": "MH-ISM-2026-05",
                "origin_region": "إسماعيلي",
                "cultivar": "إسماعيلي نادر (Ismaili)",
                "elevation_meters": 2500,
                "processing_method": "تجفيف طبيعي",
                "roast_level": "فاتح",
                "roast_date": today - timedelta(days=1),
                "weight_grams": 250,
                "price_usd": 45.00,
                "stock": 20,
                "tasting_notes_ar": "زهر البرتقال، خوخ أبيض، شاي أبيض، عسل جبلي",
                "story_ar": "من أعلى مدرجات الإسماعيلي على ارتفاع 2500 متر، دفعة محدودة للغاية تُظهر نقاءً عطرياً ينافس أندر سلالات العالم.",
                "flavor_acidity": 9,
                "flavor_sweetness": 9,
                "flavor_body": 7,
                "flavor_floral": 10,
                "flavor_spice": 5,
                "flavor_cocoa": 6,
                "is_featured": True,
                "image": "/static/img/coffee-ismaili.jpg",
            },
            {
                "category_slug": "khawlan",
                "name_ar": "خولان العريق — خولاني تقليدي",
                "name_en": "Khawlan Ancient Heritage",
                "slug": "khawlan-ancient-khawlani",
                "sku": "MH-006",
                "batch_id": "MH-KHW-2026-06",
                "origin_region": "خولاني",
                "cultivar": "خولاني أصيل (Khawlani)",
                "elevation_meters": 2150,
                "processing_method": "تجفيف تقليدي على السطوح",
                "roast_level": "متوسط غامق",
                "roast_date": today - timedelta(days=7),
                "weight_grams": 250,
                "price_usd": 29.00,
                "stock": 50,
                "tasting_notes_ar": "تمر صقعي، هيل عربي، بندق محمص، كاكاو",
                "story_ar": "تراث خولاني أصيل يُجفف تحت شمس الجبال الصافية على السطوح الحجرية التقليدية، مثالي للإسبريسو والقهوة المختصة الدافئة.",
                "flavor_acidity": 5,
                "flavor_sweetness": 8,
                "flavor_body": 9,
                "flavor_floral": 4,
                "flavor_spice": 9,
                "flavor_cocoa": 9,
                "is_featured": False,
                "image": "/static/img/coffee-khawlan.jpg",
            },
            {
                "category_slug": "yafai",
                "name_ar": "يافع السامي — يافعي مختص",
                "name_en": "Yafi Elevated Reserve",
                "slug": "yafi-elevated-yafai",
                "sku": "MH-007",
                "batch_id": "MH-YAF-2026-07",
                "origin_region": "يافعي",
                "cultivar": "برعي / عديني يافعي",
                "elevation_meters": 2200,
                "processing_method": "تجفيف طبيعي",
                "roast_level": "متوسط",
                "roast_date": today - timedelta(days=5),
                "weight_grams": 250,
                "price_usd": 33.00,
                "stock": 35,
                "tasting_notes_ar": "قشر برتقال مسكر، زبيب ذهبي، كراميل، قرنفل",
                "story_ar": "محصول مرتفعات يافع الجنوبية المزروع في مدرجات صخرية وعرة دون أي أسمدة كيميائية.",
                "flavor_acidity": 7,
                "flavor_sweetness": 8,
                "flavor_body": 8,
                "flavor_floral": 6,
                "flavor_spice": 8,
                "flavor_cocoa": 8,
                "is_featured": False,
                "image": "/static/img/coffee-yafi.jpg",
            },
            {
                "category_slug": "raymah",
                "name_ar": "ريمة الخضراء — مغسول جبلي",
                "name_en": "Raymah Mountain Washed",
                "slug": "raymah-mountain-washed",
                "sku": "MH-008",
                "batch_id": "MH-RYM-2026-08",
                "origin_region": "ريمة",
                "cultivar": "توفاحي (Tufahi)",
                "elevation_meters": 2100,
                "processing_method": "مغسول جبلي",
                "roast_level": "فاتح - متوسط",
                "roast_date": today - timedelta(days=9),
                "weight_grams": 250,
                "price_usd": 28.00,
                "stock": 42,
                "tasting_notes_ar": "تفاح أحمر، شاي أسود، ليمون حلو، زهور بيضاء",
                "story_ar": "نقاء لافت بفضل الغسيل الجبلي بمياه الينابيع الباردة في جبال ريمة الضبابية.",
                "flavor_acidity": 8,
                "flavor_sweetness": 7,
                "flavor_body": 7,
                "flavor_floral": 8,
                "flavor_spice": 4,
                "flavor_cocoa": 6,
                "is_featured": False,
                "image": "/static/img/coffee-raymah.jpg",
            },
            {
                "category_slug": "haraz",
                "name_ar": "مزيج مخاء الإمبراطوري — إصدار المئوية",
                "name_en": "Mocha Imperial Centennial",
                "slug": "mocha-imperial-reserve",
                "sku": "MH-009",
                "batch_id": "MH-MCH-2026-09",
                "origin_region": "حراز",
                "cultivar": "مزيج جعدي ودوائري وإسماعيلي",
                "elevation_meters": 2400,
                "processing_method": "تخمير مزدوج مختار",
                "roast_level": "متوسط فاتح",
                "roast_date": today - timedelta(days=2),
                "weight_grams": 250,
                "price_usd": 48.00,
                "stock": 18,
                "tasting_notes_ar": "توت بري، عسل ملكي، عنبر عطري، شوكولاتة غنية",
                "story_ar": "أرقى إصدارات دار مُوكا هيريتيج: توليفة محدودة من ثلاث مزارع حائزة على جوائز التميز اليمنية.",
                "flavor_acidity": 8,
                "flavor_sweetness": 10,
                "flavor_body": 9,
                "flavor_floral": 9,
                "flavor_spice": 7,
                "flavor_cocoa": 9,
                "is_featured": True,
                "image": "/static/img/coffee-imperial.jpg",
            },
        ]

        created_products = []
        for pdata in products_seed:
            cat = cat_map[pdata.pop("category_slug")]
            img_url = pdata.pop("image")
            prod = Product(category_id=cat.id, **pdata)
            db.add(prod)
            db.flush()
            db.add(
                ProductImage(
                    product_id=prod.id,
                    image_url=img_url,
                    alt_text_ar=prod.name_ar,
                    is_primary=True,
                    sort_order=0,
                )
            )
            created_products.append(prod)

        # 3. Users (Admin + Customer 1 + Customer 2)
        admin = User(
            full_name="مدير دار مُوكا هيريتيج",
            email="admin@mochaheritage.ye",
            password_hash=hash_password("Admin@Mocha2026!"),
            role="admin",
            phone="+967770001000",
        )
        sara = User(
            full_name="سارة الحرازي",
            email="sara@mochaheritage.ye",
            password_hash=hash_password("MochaUser123!"),
            role="customer",
            phone="+966501112233",
        )
        tariq = User(
            full_name="طارق اليافعي",
            email="tariq@mochaheritage.ye",
            password_hash=hash_password("TariqUser123!"),
            role="customer",
            phone="+967771234567",
        )
        db.add_all([admin, sara, tariq])
        db.flush()

        # Generate 2 personal discount codes for every user
        generate_personal_discount_codes(db, admin)
        generate_personal_discount_codes(db, sara)
        generate_personal_discount_codes(db, tariq)

        # Global seasonal discount code
        db.add(
            DiscountCode(
                code="YEMEN20",
                user_id=None,
                discount_type="percent",
                discount_value=20.0,
                min_order_usd=30.0,
                is_personal=False,
                is_used=False,
                is_active=True,
                expires_at=utcnow() + timedelta(days=180),
                description_ar="عرض موسم الحصاد اليمني (20% خصم)",
            )
        )

        # Addresses
        sara_addr = Address(
            user_id=sara.id,
            label="المنزل - الرياض",
            recipient_name="سارة الحرازي",
            phone="+966501112233",
            country="السعودية",
            city="الرياض",
            street_line="حي السفارات، طريق الملك خالد 44",
            postal_code="12511",
            is_default=True,
        )
        tariq_addr = Address(
            user_id=tariq.id,
            label="العمل - صنعاء",
            recipient_name="طارق اليافعي",
            phone="+967771234567",
            country="اليمن",
            city="صنعاء",
            street_line="شارع حدة، برج البن 12",
            postal_code="00967",
            is_default=True,
        )
        db.add_all([sara_addr, tariq_addr])
        db.flush()

        # Sample Orders & Payments for both users (supports Orders page & IDOR testing)
        order_sara = Order(
            order_number="MH-2026-1001",
            user_id=sara.id,
            address_id=sara_addr.id,
            shipping_snapshot_json=json.dumps({"city": "الرياض", "country": "السعودية", "recipient": "سارة الحرازي"}, ensure_ascii=False),
            currency="USD",
            subtotal_usd=34.00,
            discount_usd=0.0,
            subscription_discount_usd=0.0,
            gift_wrap_fee_usd=5.00,
            shipping_fee_usd=8.00,
            total_usd=47.00,
            is_gift_wrap=True,
            gift_message="تذوقي عبير جبال حراز الأصيل",
            status="delivered",
        )
        order_tariq = Order(
            order_number="MH-2026-1002",
            user_id=tariq.id,
            address_id=tariq_addr.id,
            shipping_snapshot_json=json.dumps({"city": "صنعاء", "country": "اليمن", "recipient": "طارق اليافعي"}, ensure_ascii=False),
            currency="USD",
            subtotal_usd=45.00,
            discount_usd=0.0,
            subscription_discount_usd=0.0,
            gift_wrap_fee_usd=0.0,
            shipping_fee_usd=8.00,
            total_usd=53.00,
            status="roasting",
        )
        db.add_all([order_sara, order_tariq])
        db.flush()

        db.add_all([
            OrderItem(
                order_id=order_sara.id,
                product_id=created_products[0].id,
                product_name_ar=created_products[0].name_ar,
                batch_id=created_products[0].batch_id,
                item_type="single",
                weight_grams=250,
                quantity=1,
                unit_price_usd=34.00,
                line_total_usd=34.00,
            ),
            OrderItem(
                order_id=order_tariq.id,
                product_id=created_products[4].id,
                product_name_ar=created_products[4].name_ar,
                batch_id=created_products[4].batch_id,
                item_type="single",
                weight_grams=250,
                quantity=1,
                unit_price_usd=45.00,
                line_total_usd=45.00,
            ),
        ])

        db.add_all([
            Payment(
                order_id=order_sara.id,
                user_id=sara.id,
                payment_method="mock_card",
                card_last4="4242",
                amount_usd=47.00,
                currency="USD",
                amount_display=47.00,
                status="paid",
                transaction_ref=f"TXN-{uuid.uuid4().hex[:10].upper()}",
            ),
            Payment(
                order_id=order_tariq.id,
                user_id=tariq.id,
                payment_method="mock_wallet",
                card_last4="8899",
                amount_usd=53.00,
                currency="USD",
                amount_display=53.00,
                status="paid",
                transaction_ref=f"TXN-{uuid.uuid4().hex[:10].upper()}",
            ),
        ])

        db.add(Wishlist(user_id=sara.id, product_id=created_products[1].id))
        db.add(Wishlist(user_id=sara.id, product_id=created_products[8].id))

        db.add(
            AuditLog(
                user_id=admin.id,
                actor_email=admin.email,
                event_type="SYSTEM_SEEDED",
                severity="INFO",
                endpoint="/seed",
                method="SYS",
                ip_address="127.0.0.1",
                details_json=json.dumps({"products": 9, "categories": 6, "users": 3}, ensure_ascii=False),
            )
        )

        db.commit()
        return True
    finally:
        db.close()


if __name__ == "__main__":
    created = ensure_seeded()
    print("[MOCHA HERITAGE VULNERABLE] Seed status:", "Seeded fresh database." if created else "Database already initialized.")
