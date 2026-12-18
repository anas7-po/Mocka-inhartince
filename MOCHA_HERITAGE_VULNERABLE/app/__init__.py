from flask import Flask
from app.config import Config
from app.database import SessionLocal
from app.utils import format_price, get_currency, get_current_user, get_or_create_cart
from seed_data import ensure_seeded


def create_app(test_config: dict | None = None):
    app = Flask(
        __name__,
        template_folder="../templates",
        static_folder="../static",
    )
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    db_uri = app.config["SQLALCHEMY_DATABASE_URI"]
    ensure_seeded(db_uri)

    from app.routes_pages import pages_bp
    from app.routes_api import api_bp

    app.register_blueprint(pages_bp)
    app.register_blueprint(api_bp)

    @app.context_processor
    def inject_globals():
        db = SessionLocal()
        user = get_current_user(db)
        cart = get_or_create_cart(db, user)
        cart_count = sum(max(0, i.quantity) for i in cart.items)
        return {
            "current_user": user,
            "active_currency": get_currency(),
            "format_price": format_price,
            "cart_count": cart_count,
            "lab_mode": Config.LAB_MODE,
            "lab_port": app.config.get("PORT", Config.PORT),
        }

    @app.teardown_appcontext
    def remove_session(_exception=None):
        SessionLocal.remove()

    return app
