import sys

import pytest
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.cli import create_admin
from app.models import User
from app.security import verify_password


@pytest.fixture
def admin_command(monkeypatch: pytest.MonkeyPatch, engine: Engine) -> None:
    monkeypatch.setattr("app.cli.get_engine", lambda: engine)
    monkeypatch.setattr("app.cli.getpass", lambda prompt: "password123")
    monkeypatch.setattr(
        sys,
        "argv",
        ["todos-admin", "--email", "NEW@EXAMPLE.COM", "--username", "NEW_ADMIN"],
    )


def test_bootstrap_creates_normalized_admin(admin_command: None, db: Session) -> None:
    create_admin()
    user = db.scalar(select(User).where(User.username == "new_admin"))
    assert user is not None
    assert user.email == "new@example.com"
    assert user.is_admin and user.is_active
    assert verify_password("password123", user.hashed_password)


def test_bootstrap_reports_duplicate_account(admin_command: None) -> None:
    create_admin()
    with pytest.raises(SystemExit, match="already exists"):
        create_admin()


def test_bootstrap_rejects_mismatched_passwords(
    admin_command: None, monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    passwords = iter(["password123", "different-password"])
    monkeypatch.setattr("app.cli.getpass", lambda prompt: next(passwords))
    with pytest.raises(SystemExit, match="Passwords do not match"):
        create_admin()
    assert db.scalar(select(User)) is None
