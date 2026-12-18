import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_DIR = BASE_DIR / "database"
DB_DIR.mkdir(parents=True, exist_ok=True)


class Config:
    APP_NAME = "MOCHA HERITAGE"
    APP_NAME_AR = "مُوكا هيريتيج"
    LAB_MODE = "VULNERABLE"
    PORT = int(os.environ.get("MOCHA_PORT", 8006))
    HOST = os.environ.get("MOCHA_HOST", "127.0.0.1")
    SECRET_KEY = os.environ.get("MOCHA_SECRET_KEY", "mocha-heritage-vulnerable-lab-key-8001")
    DATABASE_PATH = os.environ.get("MOCHA_DB_PATH", str(DB_DIR / "mocha_vulnerable.db"))
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{DATABASE_PATH}"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    SUPPORTED_CURRENCIES = {
        "USD": {"symbol": "$", "name_ar": "دولار أمريكي", "rate": 1.0},
        "SAR": {"symbol": "ر.س", "name_ar": "ريال سعودي", "rate": 3.75},
        "YER": {"symbol": "ر.ي", "name_ar": "ريال يمني", "rate": 530.0},
    }

    TASTING_BOX_PRICE_USD = 42.00
    SUBSCRIPTION_DISCOUNT_RATE = 0.15
    GIFT_WRAP_FEE_USD = 5.00
    SHIPPING_FEE_USD = 8.00
    FREE_SHIPPING_THRESHOLD_USD = 75.00
