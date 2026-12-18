from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker


class Base(DeclarativeBase):
    pass


_engine = None
SessionLocal = scoped_session(sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False))


def init_engine(database_uri: str):
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = create_engine(
        database_uri,
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    SessionLocal.configure(bind=_engine)
    return _engine


def get_engine():
    return _engine


def create_all_tables():
    from app import models  # noqa: F401
    Base.metadata.create_all(bind=_engine)


def drop_all_tables():
    from app import models  # noqa: F401
    Base.metadata.drop_all(bind=_engine)
