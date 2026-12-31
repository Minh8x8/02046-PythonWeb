# To-dos API

A FastAPI application using Uvicorn, SQLAlchemy 2, Alembic, and PostgreSQL.
Includes a lightweight, responsive HTML/CSS/JavaScript UI served by FastAPI.
There is no separate frontend server, Node.js dependency, or build step.

## Design

- **User:** all requested fields; unique, lowercase email and username.
  Passwords are Argon2 hashes and never included in user responses.
- **Company:** all requested fields; `mode` is `active` or `inactive`;
  `rating` is a finite number from 0 to 5.
- **Task:** all requested fields, plus a required `owner_id` and optional
  `company_id`. Status is `todo`, `in_progress`, or `done`; priority is
  `low`, `medium`, or `high`.
- Users register and sign in with a username **or email**. Active users manage
  only their own tasks and can read companies. Administrators manage all tasks,
  users, and companies. New tasks always belong to the signed-in user.
- Public registration and self-service updates cannot set admin/active flags.
  Access to another user's task returns 404 rather than disclosing its existence.
- Deleting a company keeps its tasks and clears their company link.
  Deleting a user also deletes that user's tasks.
- PATCH requires at least one field. Omitted fields are unchanged; only
  `company_id` accepts explicit `null`, which removes the company link.

## Structure

```text
app/
  main.py          FastAPI application and router registration
  config.py        Validated environment settings
  database.py      SQLAlchemy base, engine, request-scoped sessions
  models.py        Database models and enums
  schemas.py       Pydantic request/response validation
  security.py      Argon2 and JWT helpers
  dependencies.py  Authentication and admin authorization
  queries.py       Shared ownership queries and database error handling
  cli.py           Safe administrator bootstrap
  routers/         Authentication, users, companies, tasks
  static/          Browser UI, stylesheet, and API client
alembic/           Versioned PostgreSQL schema migrations
tests/             PostgreSQL-backed API and migration tests
```

## Run locally (PowerShell)

Requires Python 3.12+ and PostgreSQL 17 (or Docker Compose).
Run all commands from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

Edit `.env` with your local configuration:

```dotenv
POSTGRES_USER=todos
POSTGRES_PASSWORD=YOUR_LOCAL_DATABASE_PASSWORD
POSTGRES_DB=todos
DATABASE_URL=postgresql+psycopg://todos:YOUR_LOCAL_DATABASE_PASSWORD@localhost:5432/todos
JWT_SECRET=YOUR_RANDOM_SECRET_AT_LEAST_32_CHARACTERS
ACCESS_TOKEN_EXPIRE_MINUTES=30
```

Generate separate random values for the database password and signing secret:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

URL-encode a database password containing reserved URL characters in
`DATABASE_URL`; use its unencoded value for `POSTGRES_PASSWORD`.
Do not commit `.env`. Missing/invalid configuration causes startup to fail
instead of silently using an insecure secret or a different database.

```powershell
docker compose up -d --wait db
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\todos-admin.exe --email admin@example.com --username admin
.\.venv\Scripts\uvicorn.exe app.main:app --reload
```

The admin command prompts for a password and confirmation; there is no default
admin account. With an existing PostgreSQL server, create the database and role,
set `DATABASE_URL`, and skip the Docker command.

Open **http://127.0.0.1:8000/** for the application, **/docs** for Swagger or
**http://127.0.0.1:8000/redoc** for ReDoc.
The OpenAPI document is at `/openapi.json`.

Alternatively, with [uv](https://docs.astral.sh/uv/), use
`uv sync --locked --extra dev` and `uv run` in place of the virtualenv executable
prefix. The committed `uv.lock` captures the verified dependency versions.

## Browser UI

- Sign in with a username/email, or create a regular user account.
- Create, edit, and delete tasks; set status, priority, and an optional company.
- Search and filter tasks with paginated results.
- Read companies; administrators can create, edit, and delete them.
- Administrators can list users, change active/admin flags, and delete users.
  The UI does not offer destructive changes to your own administrator account.
- API errors are displayed in the page or the editing dialog.

The UI uses the same-origin `/api/v1` endpoints; backend permissions still
enforce access regardless of which controls are visible. JWTs are stored in
`sessionStorage` for the current browser tab, survive reloads, and are removed
on sign-out or an expired session. Sign-out clears this tab's token; it does not
revoke the JWT on the server. User-provided content is rendered as text, not HTML.

For WSL, keep using the same Uvicorn command:

```bash
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/todos-api"
uv run --locked uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000/** in your Windows browser. No extra UI setup is needed.

## API routes

All resource routes are prefixed with `/api/v1`.

| Method | Route | Access |
| --- | --- | --- |
| POST | `/auth/register` | Public; creates a regular active user |
| POST | `/auth/token` | Public; OAuth2 form fields `username`, `password` |
| GET, PATCH | `/users/me` | Signed-in user |
| GET | `/users` | Admin |
| GET, PATCH, DELETE | `/users/{id}` | Admin |
| GET | `/companies`, `/companies/{id}` | Signed-in user |
| POST | `/companies` | Admin |
| PATCH, DELETE | `/companies/{id}` | Admin |
| GET, POST | `/tasks` | Signed-in user; list restricted to owner unless admin |
| GET, PATCH, DELETE | `/tasks/{id}` | Owner or admin |
| GET | `/health` (no version prefix) | Public; liveness, not DB readiness |

Lists return JSON arrays, ordered by ID, with `skip=0` and `limit=20` by
default (`limit` range: 1-100). Supported filters:

- Tasks: `status`, `priority`, `company_id`, `owner_id`, `q` (summary/description).
  A regular user's `owner_id` filter never bypasses their ownership restriction.
- Companies: `mode`, `min_rating`, `q` (name).
- Users: `q` (username/email).

Search is case-insensitive and treats `%`/`_` as literal text, not SQL wildcards.
Creates return 201, deletes return 204 with no body, invalid inputs return 422,
invalid credentials return 401, admin-only operations return 403, missing or
inaccessible resources return 404, and uniqueness/integrity conflicts return 409.

### Example workflow

1. Register via `/auth/register`:

   ```json
   {
     "email": "alice@example.com",
     "username": "alice",
     "first_name": "Alice",
     "last_name": "Nguyen",
     "password": "YOUR_ACCOUNT_PASSWORD"
   }
   ```

2. In Swagger, click **Authorize**, enter the username/email and password,
   and authorize. Direct clients obtain a token from `/auth/token` using
   `application/x-www-form-urlencoded` and send
   `Authorization: Bearer <access_token>` on protected requests.
3. Create a task via `POST /tasks`:

   ```json
   {
     "summary": "Finish the FastAPI assignment",
     "description": "Add models, validation, queries, routes, and authorization",
     "priority": "high"
   }
   ```

4. Use `PATCH /tasks/{id}` with `{"status": "done"}` to complete it.

JWTs expire after 30 minutes by default; sign in again to obtain a new token.
There is no refresh/logout-token mechanism. Every authenticated request loads
the user from PostgreSQL, so deactivation, deletion, and role changes take
effect immediately. Password changes do not revoke already-issued tokens.
Use HTTPS and a strong private signing secret outside local development.

## Validation

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://todos:YOUR_LOCAL_DATABASE_PASSWORD@localhost:5432/todos"
.\.venv\Scripts\pytest.exe
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
```

Tests require actual PostgreSQL and a role allowed to create schemas.
Each test run creates a random isolated schema, applies the real Alembic
migration, and removes **only that schema** afterward. No existing application
tables are reset. Tests cover authentication, ownership/admin access, validation,
CRUD/filtering, administrator bootstrap, database constraints/deletion behavior,
and migration round trips.

For subsequent schema changes:

```powershell
.\.venv\Scripts\alembic.exe revision --autogenerate -m "describe the change"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\alembic.exe check
```

Review generated migrations before applying them. Application startup never
calls `create_all`; Alembic is the only schema-management path.
