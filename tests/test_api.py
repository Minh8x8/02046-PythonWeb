from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import User
from app.security import verify_password

PREFIX = "/api/v1"


def create_task(client: TestClient, headers: dict[str, str], **fields: object) -> dict[str, object]:
    response = client.post(
        f"{PREFIX}/tasks", headers=headers, json={"summary": "Write tests", **fields}
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_company(client: TestClient, headers: dict[str, str]) -> dict[str, object]:
    response = client.post(
        f"{PREFIX}/companies",
        headers=headers,
        json={"name": "Example Company", "rating": 4.5},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_register_normalizes_and_hashes_password(client: TestClient, db: Session) -> None:
    response = client.post(
        f"{PREFIX}/auth/register",
        json={
            "email": " ALICE@Example.com ",
            "username": " Alice ",
            "first_name": " Alice ",
            "password": "  password123  ",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "alice@example.com"
    assert data["username"] == "alice"
    assert data["first_name"] == "Alice"
    assert data["is_active"] is True and data["is_admin"] is False
    assert "password" not in data and "hashed_password" not in data
    stored = db.get(User, data["id"])
    assert stored is not None
    assert stored.hashed_password != "  password123  "
    assert verify_password("  password123  ", stored.hashed_password)
    login = client.post(
        f"{PREFIX}/auth/token",
        data={"username": "ALICE@EXAMPLE.COM", "password": "  password123  "},
    )
    assert login.status_code == 200


@pytest.mark.parametrize(
    "changes",
    [
        {"email": "invalid"},
        {"username": "contains spaces"},
        {"password": "short"},
        {"is_admin": True},
        {"is_active": False},
    ],
)
def test_registration_rejects_invalid_or_privileged_fields(
    client: TestClient, changes: dict[str, object]
) -> None:
    response = client.post(
        f"{PREFIX}/auth/register",
        json={
            "email": "alice@example.com",
            "username": "alice",
            "password": "password123",
            **changes,
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("changes", [{"email": "OWNER@EXAMPLE.COM"}, {"username": "OWNER"}])
def test_duplicate_accounts_return_conflict(
    client: TestClient, owner: User, changes: dict[str, object]
) -> None:
    response = client.post(
        f"{PREFIX}/auth/register",
        json={
            "email": "new@example.com",
            "username": "newuser",
            "password": "password123",
            **changes,
        },
    )
    assert response.status_code == 409
    assert "hashed_password" not in response.text


@pytest.mark.parametrize("username", ["owner", "missing"])
def test_bad_login_returns_401(client: TestClient, owner: User, username: str) -> None:
    response = client.post(
        f"{PREFIX}/auth/token", data={"username": username, "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("path", ["/users/me", "/users", "/companies", "/tasks"])
def test_protected_routes_require_authentication(client: TestClient, path: str) -> None:
    assert client.get(f"{PREFIX}{path}").status_code == 401


@pytest.mark.parametrize("token_kind", ["expired", "bad_signature", "bad_subject", "missing_exp"])
def test_invalid_tokens_are_rejected(client: TestClient, owner: User, token_kind: str) -> None:
    now = datetime.now(UTC)
    claims = {"sub": str(owner.id), "iat": now, "exp": now + timedelta(minutes=1)}
    secret = get_settings().jwt_secret.get_secret_value()
    if token_kind == "expired":
        claims["exp"] = now - timedelta(minutes=1)
    elif token_kind == "bad_signature":
        secret = "another-signing-secret-at-least-32-characters"
    elif token_kind == "bad_subject":
        claims["sub"] = "not-an-id"
    else:
        del claims["exp"]
    token = jwt.encode(claims, secret, algorithm="HS256")
    response = client.get(f"{PREFIX}/users/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_deactivation_revokes_existing_access(
    client: TestClient,
    owner: User,
    owner_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    assert (
        client.patch(
            f"{PREFIX}/users/{owner.id}", headers=admin_headers, json={"is_active": False}
        ).status_code
        == 200
    )
    assert client.get(f"{PREFIX}/users/me", headers=owner_headers).status_code == 401
    assert (
        client.post(
            f"{PREFIX}/auth/token", data={"username": "owner", "password": "password123"}
        ).status_code
        == 401
    )


def test_profile_and_admin_user_crud(
    client: TestClient,
    owner: User,
    owner_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    assert client.get(f"{PREFIX}/users/me", headers=owner_headers).json()["id"] == owner.id
    updated = client.patch(
        f"{PREFIX}/users/me",
        headers=owner_headers,
        json={"first_name": "Updated", "password": "new-password123"},
    )
    assert updated.status_code == 200
    assert updated.json()["first_name"] == "Updated"
    assert "hashed_password" not in updated.json()
    assert (
        client.post(
            f"{PREFIX}/auth/token", data={"username": "owner", "password": "password123"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"{PREFIX}/auth/token", data={"username": "owner", "password": "new-password123"}
        ).status_code
        == 200
    )
    assert client.get(f"{PREFIX}/users", headers=owner_headers).status_code == 403
    assert client.get(f"{PREFIX}/users/{owner.id}", headers=owner_headers).status_code == 403
    users = client.get(f"{PREFIX}/users?q=OWNER", headers=admin_headers)
    assert users.status_code == 200
    assert [item["id"] for item in users.json()] == [owner.id]
    assert client.get(f"{PREFIX}/users/{owner.id}", headers=admin_headers).status_code == 200
    assert (
        client.patch(
            f"{PREFIX}/users/{owner.id}", headers=admin_headers, json={"is_admin": True}
        ).status_code
        == 200
    )
    assert client.get(f"{PREFIX}/users", headers=owner_headers).status_code == 200
    assert client.delete(f"{PREFIX}/users/{owner.id}", headers=admin_headers).status_code == 204
    assert client.get(f"{PREFIX}/users/me", headers=owner_headers).status_code == 401


def test_users_cannot_self_promote(client: TestClient, owner_headers: dict[str, str]) -> None:
    assert (
        client.patch(
            f"{PREFIX}/users/me", headers=owner_headers, json={"is_admin": True}
        ).status_code
        == 422
    )


def test_task_ownership_admin_access_and_crud(
    client: TestClient,
    owner: User,
    owner_headers: dict[str, str],
    other_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    task = create_task(client, owner_headers, summary="  Finish assignment  ")
    task_id = task["id"]
    assert task["summary"] == "Finish assignment"
    assert task["owner_id"] == owner.id and task["company_id"] is None
    assert task["status"] == "todo" and task["priority"] == "medium"
    assert client.get(f"{PREFIX}/tasks", headers=other_headers).json() == []
    assert client.get(f"{PREFIX}/tasks?owner_id={owner.id}", headers=other_headers).json() == []
    assert client.get(f"{PREFIX}/tasks/{task_id}", headers=other_headers).status_code == 404
    assert (
        client.patch(
            f"{PREFIX}/tasks/{task_id}", headers=other_headers, json={"status": "done"}
        ).status_code
        == 404
    )
    assert client.delete(f"{PREFIX}/tasks/{task_id}", headers=other_headers).status_code == 404
    assert client.get(f"{PREFIX}/tasks/{task_id}", headers=owner_headers).status_code == 200
    assert len(client.get(f"{PREFIX}/tasks", headers=admin_headers).json()) == 1
    assert client.get(f"{PREFIX}/tasks/{task_id}", headers=admin_headers).status_code == 200
    assert (
        client.patch(
            f"{PREFIX}/tasks/{task_id}", headers=admin_headers, json={"status": "in_progress"}
        ).status_code
        == 200
    )
    updated = client.patch(
        f"{PREFIX}/tasks/{task_id}",
        headers=owner_headers,
        json={"status": "done", "priority": "high"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "done" and updated.json()["priority"] == "high"
    deleted = client.delete(f"{PREFIX}/tasks/{task_id}", headers=admin_headers)
    assert deleted.status_code == 204 and deleted.content == b""
    assert client.get(f"{PREFIX}/tasks/{task_id}", headers=owner_headers).status_code == 404


def test_task_filters_pagination_and_literal_search(
    client: TestClient,
    owner: User,
    owner_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    company = create_company(client, admin_headers)
    selected = create_task(
        client,
        owner_headers,
        summary="Deploy_100%",
        status="done",
        priority="high",
        company_id=company["id"],
    )
    second = create_task(client, owner_headers, summary="Other", description="deployment")
    create_task(client, admin_headers, summary="Deploy_100%", status="done", priority="high")
    result = client.get(
        f"{PREFIX}/tasks",
        headers=owner_headers,
        params={
            "status": "done",
            "priority": "high",
            "company_id": company["id"],
            "owner_id": owner.id,
            "q": "DEPLOY_100%",
        },
    )
    assert result.status_code == 200
    assert [item["id"] for item in result.json()] == [selected["id"]]
    literal = client.get(f"{PREFIX}/tasks?q=%25", headers=owner_headers)
    assert [item["id"] for item in literal.json()] == [selected["id"]]
    page = client.get(f"{PREFIX}/tasks?skip=1&limit=1", headers=owner_headers)
    assert [item["id"] for item in page.json()] == [second["id"]]
    description = client.get(f"{PREFIX}/tasks?q=DEPLOYMENT", headers=owner_headers)
    assert [item["id"] for item in description.json()] == [second["id"]]


@pytest.mark.parametrize(
    "changes",
    [
        {"summary": "  "},
        {"summary": "x" * 201},
        {"status": "unknown"},
        {"priority": "urgent"},
        {"company_id": 0},
        {"company_id": 2_147_483_648},
        {"owner_id": 99},
    ],
)
def test_task_create_validation(
    client: TestClient, owner_headers: dict[str, str], changes: dict[str, object]
) -> None:
    assert (
        client.post(
            f"{PREFIX}/tasks",
            headers=owner_headers,
            json={"summary": "Valid", **changes},
        ).status_code
        == 422
    )


@pytest.mark.parametrize("changes", [{}, {"summary": None}, {"status": None}, {"owner_id": 99}])
def test_task_patch_validation(
    client: TestClient, owner_headers: dict[str, str], changes: dict[str, object]
) -> None:
    task = create_task(client, owner_headers)
    assert (
        client.patch(
            f"{PREFIX}/tasks/{task['id']}", headers=owner_headers, json=changes
        ).status_code
        == 422
    )


def test_company_crud_and_optional_task_relationship(
    client: TestClient, owner_headers: dict[str, str], admin_headers: dict[str, str]
) -> None:
    assert (
        client.post(
            f"{PREFIX}/companies", headers=owner_headers, json={"name": "Forbidden"}
        ).status_code
        == 403
    )
    company = create_company(client, admin_headers)
    company_id = company["id"]
    assert client.get(f"{PREFIX}/companies/{company_id}", headers=owner_headers).status_code == 200
    assert (
        client.get(
            f"{PREFIX}/companies?mode=active&min_rating=4&q=EXAMPLE", headers=owner_headers
        ).json()[0]["id"]
        == company_id
    )
    assert client.get(f"{PREFIX}/companies?min_rating=5", headers=owner_headers).json() == []
    assert (
        client.patch(
            f"{PREFIX}/companies/{company_id}", headers=owner_headers, json={"mode": "inactive"}
        ).status_code
        == 403
    )
    assert (
        client.delete(f"{PREFIX}/companies/{company_id}", headers=owner_headers).status_code == 403
    )
    assert (
        client.patch(
            f"{PREFIX}/companies/{company_id}", headers=admin_headers, json={"mode": "inactive"}
        ).json()["mode"]
        == "inactive"
    )
    task = create_task(client, owner_headers, company_id=company_id)
    unlinked = client.patch(
        f"{PREFIX}/tasks/{task['id']}", headers=owner_headers, json={"company_id": None}
    )
    assert unlinked.status_code == 200 and unlinked.json()["company_id"] is None
    assert (
        client.patch(
            f"{PREFIX}/tasks/{task['id']}", headers=owner_headers, json={"company_id": company_id}
        ).status_code
        == 200
    )
    assert (
        client.delete(f"{PREFIX}/companies/{company_id}", headers=admin_headers).status_code == 204
    )
    persisted = client.get(f"{PREFIX}/tasks/{task['id']}", headers=owner_headers)
    assert persisted.status_code == 200 and persisted.json()["company_id"] is None


@pytest.mark.parametrize(
    "changes",
    [
        {"name": ""},
        {"rating": -0.01},
        {"rating": 5.01},
        {"rating": "NaN"},
        {"rating": "Infinity"},
        {"mode": "unknown"},
    ],
)
def test_company_validation(
    client: TestClient, admin_headers: dict[str, str], changes: dict[str, object]
) -> None:
    assert (
        client.post(
            f"{PREFIX}/companies", headers=admin_headers, json={"name": "Valid", **changes}
        ).status_code
        == 422
    )


@pytest.mark.parametrize("rating", [0, 5])
def test_company_rating_inclusive_boundaries(
    client: TestClient, admin_headers: dict[str, str], rating: int
) -> None:
    response = client.post(
        f"{PREFIX}/companies", headers=admin_headers, json={"name": "Boundary", "rating": rating}
    )
    assert response.status_code == 201
    assert response.json()["rating"] == rating


def test_unknown_company_returns_404(client: TestClient, owner_headers: dict[str, str]) -> None:
    assert (
        client.post(
            f"{PREFIX}/tasks",
            headers=owner_headers,
            json={"summary": "Valid", "company_id": 999},
        ).status_code
        == 404
    )
    task = create_task(client, owner_headers)
    assert (
        client.patch(
            f"{PREFIX}/tasks/{task['id']}", headers=owner_headers, json={"company_id": 999}
        ).status_code
        == 404
    )
    assert (
        client.get(f"{PREFIX}/tasks/{task['id']}", headers=owner_headers).json()["company_id"]
        is None
    )


def test_deleting_user_cascades_only_their_tasks(
    client: TestClient,
    owner: User,
    owner_headers: dict[str, str],
    other_headers: dict[str, str],
    admin_headers: dict[str, str],
) -> None:
    removed = create_task(client, owner_headers)
    retained = create_task(client, other_headers)
    assert client.delete(f"{PREFIX}/users/{owner.id}", headers=admin_headers).status_code == 204
    tasks = client.get(f"{PREFIX}/tasks", headers=admin_headers).json()
    assert [task["id"] for task in tasks] == [retained["id"]]
    assert client.get(f"{PREFIX}/tasks/{removed['id']}", headers=admin_headers).status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/tasks?limit=101",
        "/tasks?skip=-1",
        "/tasks?status=unknown",
        "/tasks?owner_id=2147483648",
        "/tasks/2147483648",
        "/tasks/0",
        "/companies/2147483648",
        "/companies?min_rating=5.01",
        "/users/2147483648",
    ],
)
def test_query_and_path_validation(
    client: TestClient, admin_headers: dict[str, str], path: str
) -> None:
    assert client.get(f"{PREFIX}{path}", headers=admin_headers).status_code == 422


def test_openapi_and_liveness(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
    document = client.get("/openapi.json").json()
    assert f"{PREFIX}/tasks" in document["paths"]
    oauth = document["components"]["securitySchemes"]["OAuth2PasswordBearer"]
    assert oauth["flows"]["password"]["tokenUrl"] == f"{PREFIX}/auth/token"


def test_browser_ui_and_assets_are_public(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'id="login-form"' in response.text
    assert 'src="/static/app.js"' in response.text
    assert 'href="/static/styles.css"' in response.text
    for asset in ("app.js", "styles.css"):
        assert client.get(f"/static/{asset}").status_code == 200
    assert client.get("/static/missing.js").status_code == 404
    assert client.get("/static/../config.py").status_code == 404
