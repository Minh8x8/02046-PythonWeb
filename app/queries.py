from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Task, User


def get_or_404[Model: Base](db: Session, model: type[Model], record_id: int) -> Model:
    record = db.get(model, record_id)
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    return record


def visible_tasks(user: User) -> Select[tuple[Task]]:
    query = select(Task)
    if not user.is_admin:
        query = query.where(Task.owner_id == user.id)
    return query


def get_task_or_404(db: Session, user: User, task_id: int) -> Task:
    task = db.scalar(visible_tasks(user).where(Task.id == task_id))
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


def commit_changes(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Operation conflicts with existing data",
        ) from exc
