from fastapi import APIRouter, Query, Response, status
from sqlalchemy import or_, select

from app.dependencies import AdminUser, CurrentUser, DbSession, ResourceId
from app.models import User
from app.queries import commit_changes, get_or_404
from app.schemas import AdminUserUpdate, UserRead, UserUpdate
from app.security import hash_password

router = APIRouter(prefix="/users", tags=["Users"])


def update_user(user: User, data: UserUpdate, db: DbSession) -> User:
    changes = data.model_dump(exclude_unset=True, exclude={"password"})
    for name, value in changes.items():
        setattr(user, name, value)
    if data.password is not None:
        user.hashed_password = hash_password(data.password)
    commit_changes(db)
    db.refresh(user)
    return user


@router.get("/me", response_model=UserRead)
def read_me(current_user: CurrentUser) -> User:
    return current_user


@router.patch("/me", response_model=UserRead)
def update_me(data: UserUpdate, current_user: CurrentUser, db: DbSession) -> User:
    return update_user(current_user, data, db)


@router.get("", response_model=list[UserRead])
def list_users(
    db: DbSession,
    admin: AdminUser,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    q: str | None = Query(None, min_length=1, max_length=200),
) -> list[User]:
    query = select(User)
    if q is not None:
        query = query.where(
            or_(
                User.username.icontains(q.strip(), autoescape=True),
                User.email.icontains(q.strip(), autoescape=True),
            )
        )
    return list(db.scalars(query.order_by(User.id).offset(skip).limit(limit)))


@router.get("/{user_id}", response_model=UserRead)
def read_user(user_id: ResourceId, db: DbSession, admin: AdminUser) -> User:
    return get_or_404(db, User, user_id)


@router.patch("/{user_id}", response_model=UserRead)
def admin_update_user(
    user_id: ResourceId, data: AdminUserUpdate, db: DbSession, admin: AdminUser
) -> User:
    return update_user(get_or_404(db, User, user_id), data, db)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: ResourceId, db: DbSession, admin: AdminUser) -> Response:
    db.delete(get_or_404(db, User, user_id))
    commit_changes(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
