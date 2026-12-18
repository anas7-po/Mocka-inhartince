import sys
from pathlib import Path
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _load_project_app(db_path: Path):
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app.") or mod == "seed_data":
            del sys.modules[mod]
    root_str = str(PROJECT_ROOT)
    other_str = str(PROJECT_ROOT.parent / "MOCHA_HERITAGE_SECURE")
    if other_str in sys.path:
        sys.path.remove(other_str)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)

    from app import create_app
    return create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": f"sqlite:///{db_path}"})


@pytest.fixture
def app(tmp_path):
    db_file = tmp_path / "test_vuln.db"
    application = _load_project_app(db_file)
    yield application
    from app.database import SessionLocal, get_engine
    SessionLocal.remove()
    eng = get_engine()
    if eng is not None:
        eng.dispose()


@pytest.fixture
def client(app):
    return app.test_client()
