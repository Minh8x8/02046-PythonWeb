import os
import secrets
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from alembic import command
from app.config import get_settings
from app.database import get_db, get_engine
from app.main import app
from app.models import User
from app.security import hash_password

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    database_url = os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        pytest.fail("Set TEST_DATABASE_URL to a PostgreSQL database; tests use an isolated schema")
    if make_url(database_url).drivername != "postgresql+psycopg":
        pytest.fail("TEST_DATABASE_URL must use postgresql+psycopg")
    os.environ["DATABASE_URL"] = database_url
    os.environ["JWT_SECRET"] = secrets.token_urlsafe(32)
    get_settings.cache_clear()
    get_engine.cache_clear()
    schema = f"todos_test_{uuid4().hex}"
    control_engine = create_engine(database_url)
    with control_engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    test_engine = create_engine(database_url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        with test_engine.begin() as connection:
            config = Config(str(ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        yield test_engine
    finally:
        test_engine.dispose()
        with control_engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        control_engine.dispose()
        get_settings.cache_clear()
        get_engine.cache_clear()


@pytest.fixture(autouse=True)
def clean_tables(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE tasks, companies, users RESTART IDENTITY CASCADE"))


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    def override_db() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def create_account(db: Session, username: str, *, admin: bool = False) -> User:
    user = User(
        email=f"{username}@example.com",
        username=username,
        hashed_password=hash_password("password123"),
        is_admin=admin,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def owner(db: Session) -> User:
    return create_account(db, "owner")


@pytest.fixture
def other_user(db: Session) -> User:
    return create_account(db, "other")


@pytest.fixture
def admin(db: Session) -> User:
    return create_account(db, "admin", admin=True)


def auth_headers(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/token", data={"username": username, "password": "password123"}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def owner_headers(client: TestClient, owner: User) -> dict[str, str]:
    return auth_headers(client, owner.username)


@pytest.fixture
def other_headers(client: TestClient, other_user: User) -> dict[str, str]:
    return auth_headers(client, other_user.username)


@pytest.fixture
def admin_headers(client: TestClient, admin: User) -> dict[str, str]:
    return auth_headers(client, admin.username)
