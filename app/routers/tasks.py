from fastapi import APIRouter, Query, Response, status
from sqlalchemy import or_

from app.dependencies import CurrentUser, DbSession, ResourceId
from app.models import Company, Task, TaskPriority, TaskStatus
from app.queries import commit_changes, get_or_404, get_task_or_404, visible_tasks
from app.schemas import TaskCreate, TaskRead, TaskUpdate

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(data: TaskCreate, db: DbSession, current_user: CurrentUser) -> Task:
    if data.company_id is not None:
        get_or_404(db, Company, data.company_id)
    task = Task(**data.model_dump(), owner_id=current_user.id)
    db.add(task)
    commit_changes(db)
    db.refresh(task)
    return task


@router.get("", response_model=list[TaskRead])
def list_tasks(
    db: DbSession,
    current_user: CurrentUser,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    status: TaskStatus | None = None,
    priority: TaskPriority | None = None,
    company_id: int | None = Query(None, gt=0, le=2_147_483_647),
    owner_id: int | None = Query(None, gt=0, le=2_147_483_647),
    q: str | None = Query(None, min_length=1, max_length=200),
) -> list[Task]:
    query = visible_tasks(current_user)
    if status is not None:
        query = query.where(Task.status == status)
    if priority is not None:
        query = query.where(Task.priority == priority)
    if company_id is not None:
        query = query.where(Task.company_id == company_id)
    if owner_id is not None:
        query = query.where(Task.owner_id == owner_id)
    if q is not None:
        query = query.where(
            or_(
                Task.summary.icontains(q.strip(), autoescape=True),
                Task.description.icontains(q.strip(), autoescape=True),
            )
        )
    return list(db.scalars(query.order_by(Task.id).offset(skip).limit(limit)))


@router.get("/{task_id}", response_model=TaskRead)
def read_task(task_id: ResourceId, db: DbSession, current_user: CurrentUser) -> Task:
    return get_task_or_404(db, current_user, task_id)


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(
    task_id: ResourceId, data: TaskUpdate, db: DbSession, current_user: CurrentUser
) -> Task:
    task = get_task_or_404(db, current_user, task_id)
    if data.company_id is not None:
        get_or_404(db, Company, data.company_id)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(task, name, value)
    commit_changes(db)
    db.refresh(task)
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: ResourceId, db: DbSession, current_user: CurrentUser) -> Response:
    db.delete(get_task_or_404(db, current_user, task_id))
    commit_changes(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
