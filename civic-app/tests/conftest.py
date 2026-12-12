import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from civic import create_app  # noqa: E402
from civic.auth import create_user  # noqa: E402


@pytest.fixture
def app(tmp_path):
    app = create_app({"TESTING": True, "SKIP_CSRF": True,
                      "DATABASE": str(tmp_path / "test.sqlite3"), "SECRET_KEY": "test"})
    with app.app_context():
        create_user("mod@x.org", "password123", "Mo Derator", "1 Main St", role="moderator", status="verified")
        create_user("staff@x.org", "password123", "Stef Staff", "2 Main St", role="staff", status="verified")
        create_user("res@x.org", "password123", "Rae Resident", "3 Main St", "Horace Mann", status="verified")
    return app


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, email):
    return client.post("/signin", data={"email": email, "password": "password123"})
