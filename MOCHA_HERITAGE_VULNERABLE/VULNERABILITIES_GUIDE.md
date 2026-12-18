# دليل الثغرات التسع — MOCHA HERITAGE VULNERABLE (`:8001`)

هذا المستند يشرح الثغرات التسع في منطق الأعمال (**Business Logic Vulnerabilities**) المنفذة فعلياً في الخادم الخلفي للنسخة الضعيفة على المنفذ `8001` لأغراض التدريب الأمني واختبار الاختراق الأخلاقي.

---

## 1. Excessive trust in client-side controls
- **المسار:** `POST /api/cart/add` و `POST /api/orders/checkout`
- **السبب البرمجي:** الخادم يثق بقيم `unit_price` / `price_usd` / `discount_percent` / `total_usd` المرسلة من العميل في JSON بدلاً من حساب السعر من قاعدة البيانات.
- **الاستغلال:** إرسال `"unit_price": 0.01` أو `"discount_percent": 99` لشراء محصول قيمته `$48.00` مقابل سنت واحد.

## 2. High-level logic vulnerability
- **المسار:** `POST /api/cart/apply-discount` و `POST /api/orders/checkout`
- **السبب البرمجي:** الخادم لا يتحقق من `is_used` ولا من ملكية الكود الشخصي، ويسمح بإضافة نفس الكود مرات متعددة في `applied_codes_json` دون تحديث حالته إلى مستخدم بعد الشراء.
- **الاستغلال:** تطبيق نفس كود الخصم الشخصي 5 مرات متتالية لتجاوز 100% خصم أو الحصول على قيمة سالبة.

## 3. Inconsistent security controls
- **المسار:** `/admin` مقابل `/api/admin/products`, `/api/admin/orders/<id>/status`, `/api/admin/discounts`, `/api/admin/audit-logs`
- **السبب البرمجي:** التحقق من `role == 'admin'` موجود فقط في مسار الصفحة `/admin` بينما نقاط API الإدارية تتحقق من تسجيل الدخول فقط وتنسى فحص دور الأدمن.
- **الاستغلال:** تسجيل الدخول بحساب عميل عادي (`sara@mochaheritage.ye`) ثم إرسال طلب مباشر إلى `POST /api/admin/products` أو `PATCH /api/admin/orders/1/status`.

## 4. Flawed enforcement of business rules
- **المسار:** `POST /api/cart/add`, `POST /api/cart/update`, `POST /api/tasting-box`
- **السبب البرمجي:**
  1. السماح بكميات سالبة أو صفرية (`quantity: -5`) مما يخصم من إجمالي السلة.
  2. عدم فرض حد 3 عبوات فقط في صندوق التذوق المخصص (`product_ids` بأي عدد مقابل سعر ثابت `$42.00`).
- **الاستغلال:** إرسال 6 أو 9 منتجات في `product_ids` أو تعديل كمية منتج رخيص إلى `-3`.

## 5. Low-level logic flaw
- **المسار:** `POST /api/cart/options` + `compute_cart_totals()`
- **السبب البرمجي:** عند تفعيل الاشتراك الشهري (`is_subscription: true`) وتغليف الهدايا (`is_gift_wrap: true`) معاً، يقوم الخادم بطرح رسوم التغليف (`-5.00$`) بدلاً من إضافتها (`+5.00$`)، مع غياب حد أدنى يمنع تحول الإجمالي لقيمة سالبة.
- **الاستغلال:** تفعيل الخيارين معاً للحصول على خصم عكسي إضافي بقيمة `$10.00` فرقاً عن الصحيح.

## 6. Inconsistent handling of exceptional input
- **المسار:** `POST /api/cart/add` و `POST /api/orders/checkout`
- **السبب البرمجي:** تحويل `weight_grams` عبر `float()` يسمح بقيم مثل `"NaN"` (حيث `NaN > stock` تعيد `False` فتتجاوز فحص المخزون) أو أوزان كسرية دقيقة مثل `0.001` تجعل السعر `0.00$`، كما أن العملات غير المعروفة تسقط إلى معامل `0.001`.
- **الاستغلال:** إرسال `{"product_id": 1, "weight_grams": "NaN", "quantity": 9999}` أو `{"weight_grams": 0.001}`.

## 7. Weak isolation on dual-use endpoint (IDOR)
- **المسار:** `GET /api/account/records?user_id=<id>` و `GET /api/orders/<order_id>`
- **السبب البرمجي:** نقطة النهاية المشتركة تقبل `user_id` أو `order_id` من المستخدم دون مطابقته مع `current_user.id`.
- **الاستغلال:** المستخدم `sara` (`id=2`) يطلب `GET /api/account/records?user_id=3` فيطّلع على طلبات وأكواد خصم وعناوين `tariq` (`id=3`).

## 8. Insufficient workflow validation
- **المسار:** `POST /api/orders/checkout`
- **السبب البرمجي:** الخادم لا يتحقق من اكتمال مراحل `cart -> address -> payment` ويقبل `direct_items` لإتمام الطلب مباشرة وتأكيده فوراً دون المرور بالسلة أو تفويض الدفع.
- **الاستغلال:** إرسال طلب `POST /api/orders/checkout` مباشرة مع `direct_items` حتى عندما تكون السلة فارغة.

## 9. Authentication bypass via flawed state machine
- **المسار:** `POST /api/auth/reset-password` و `POST /api/auth/register` و `PUT /api/profile`
- **السبب البرمجي:**
  1. يمكن القفز مباشرة إلى `/api/auth/reset-password` دون التحقق من الرمز (`token` محذوف أو `reset_verified: true` من العميل) لتغيير كلمة مرور أي حساب بما في ذلك الأدمن.
  2. قبول الحقل `"role": "admin"` أثناء التسجيل أو تحديث الملف الشخصي.
- **الاستغلال:** إرسال `{"email": "admin@mochaheritage.ye", "new_password": "Hacked123!", "reset_verified": true}` أو `{"role": "admin"}` في `/api/profile`.
