from fastapi import APIRouter, Query, Response, status
from sqlalchemy import select

from app.dependencies import AdminUser, CurrentUser, DbSession, ResourceId
from app.models import Company, CompanyMode
from app.queries import commit_changes, get_or_404
from app.schemas import CompanyCreate, CompanyRead, CompanyUpdate

router = APIRouter(prefix="/companies", tags=["Companies"])


@router.post("", response_model=CompanyRead, status_code=status.HTTP_201_CREATED)
def create_company(data: CompanyCreate, db: DbSession, admin: AdminUser) -> Company:
    company = Company(**data.model_dump())
    db.add(company)
    commit_changes(db)
    db.refresh(company)
    return company


@router.get("", response_model=list[CompanyRead])
def list_companies(
    db: DbSession,
    current_user: CurrentUser,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    mode: CompanyMode | None = None,
    min_rating: float | None = Query(None, ge=0, le=5, allow_inf_nan=False),
    q: str | None = Query(None, min_length=1, max_length=200),
) -> list[Company]:
    query = select(Company)
    if mode is not None:
        query = query.where(Company.mode == mode)
    if min_rating is not None:
        query = query.where(Company.rating >= min_rating)
    if q is not None:
        query = query.where(Company.name.icontains(q.strip(), autoescape=True))
    return list(db.scalars(query.order_by(Company.id).offset(skip).limit(limit)))


@router.get("/{company_id}", response_model=CompanyRead)
def read_company(company_id: ResourceId, db: DbSession, current_user: CurrentUser) -> Company:
    return get_or_404(db, Company, company_id)


@router.patch("/{company_id}", response_model=CompanyRead)
def update_company(
    company_id: ResourceId, data: CompanyUpdate, db: DbSession, admin: AdminUser
) -> Company:
    company = get_or_404(db, Company, company_id)
    for name, value in data.model_dump(exclude_unset=True).items():
        setattr(company, name, value)
    commit_changes(db)
    db.refresh(company)
    return company


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(company_id: ResourceId, db: DbSession, admin: AdminUser) -> Response:
    db.delete(get_or_404(db, Company, company_id))
    commit_changes(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
