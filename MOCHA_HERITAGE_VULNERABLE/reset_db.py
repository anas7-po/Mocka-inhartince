from app.config import Config
from app.database import SessionLocal, drop_all_tables, init_engine
from seed_data import ensure_seeded


def reset_database():
    init_engine(Config.SQLALCHEMY_DATABASE_URI)
    SessionLocal.remove()
    drop_all_tables()
    ensure_seeded(Config.SQLALCHEMY_DATABASE_URI)
    print("[MOCHA HERITAGE VULNERABLE] Database reset and seeded cleanly.")


if __name__ == "__main__":
    reset_database()
