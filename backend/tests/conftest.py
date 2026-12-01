from __future__ import annotations

import os
import tempfile
from pathlib import Path

# Configure an isolated environment BEFORE the app is imported.
_TMP = Path(tempfile.mkdtemp(prefix="ledgerpilot-test-"))
os.environ.update(
    {
        "APP_ENV": "test",
        "DATABASE_URL": f"sqlite:///{_TMP / 'test.db'}",
        "UPLOAD_DIR": str(_TMP / "uploads"),
        "AI_PROVIDER": "mock",
        "API_TOKEN": "",
    }
)
for key in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ.pop(key, None)

import pytest  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import db as db_module  # noqa: E402
from app.services.chart_of_accounts import seed_accounts  # noqa: E402


@pytest.fixture()
def db() -> Session:
    db_module.Base.metadata.drop_all(bind=db_module.engine)
    db_module.init_db()
    session = db_module.SessionLocal()
    seed_accounts(session)
    session.commit()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
