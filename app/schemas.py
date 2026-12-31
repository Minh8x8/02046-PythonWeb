from typing import Annotated, ClassVar, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.models import CompanyMode, TaskPriority, TaskStatus

Name = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=5000)]
Username = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_]+$",
    ),
]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Rating = Annotated[float, Field(ge=0, le=5, allow_inf_nan=False)]
PositiveId = Annotated[int, Field(gt=0, le=2_147_483_647)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UpdateModel(InputModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        for name in self.model_fields_set - self.nullable_fields:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class EmailNormalization(BaseModel):
    @field_validator("email", mode="before", check_fields=False)
    @classmethod
    def normalize_email(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


class UserCreate(InputModel, EmailNormalization):
    email: Annotated[EmailStr, Field(max_length=254)]
    username: Username
    first_name: Name = ""
    last_name: Name = ""
    password: Password


class UserUpdate(UpdateModel, EmailNormalization):
    email: Annotated[EmailStr, Field(max_length=254)] | None = None
    username: Username | None = None
    first_name: Name | None = None
    last_name: Name | None = None
    password: Password | None = None


class AdminUserUpdate(UserUpdate):
    is_active: bool | None = None
    is_admin: bool | None = None


class UserRead(ReadModel):
    id: int
    email: str
    username: str
    first_name: str
    last_name: str
    is_active: bool
    is_admin: bool


class Token(ReadModel):
    access_token: str
    token_type: str = "bearer"


class CompanyCreate(InputModel):
    name: Title
    description: Description = ""
    mode: CompanyMode = CompanyMode.ACTIVE
    rating: Rating = 0


class CompanyUpdate(UpdateModel):
    name: Title | None = None
    description: Description | None = None
    mode: CompanyMode | None = None
    rating: Rating | None = None


class CompanyRead(ReadModel):
    id: int
    name: str
    description: str
    mode: CompanyMode
    rating: float


class TaskCreate(InputModel):
    summary: Title
    description: Description = ""
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM
    company_id: PositiveId | None = None


class TaskUpdate(UpdateModel):
    nullable_fields: ClassVar[frozenset[str]] = frozenset({"company_id"})

    summary: Title | None = None
    description: Description | None = None
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    company_id: PositiveId | None = None


class TaskRead(ReadModel):
    id: int
    summary: str
    description: str
    status: TaskStatus
    priority: TaskPriority
    owner_id: int
    company_id: int | None
