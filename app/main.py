from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import get_settings
from app.database import get_engine
from app.routers import auth, companies, tasks, users


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings()
    yield
    get_engine().dispose()


app = FastAPI(
    title="To-dos API",
    version="1.0.0",
    description="User-owned tasks, optional companies, and role-based administration.",
    lifespan=lifespan,
)
for router in (auth.router, users.router, companies.router, tasks.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
def health() -> dict[str, str]:
    """Liveness only; this endpoint does not check database connectivity."""
    return {"status": "ok"}
