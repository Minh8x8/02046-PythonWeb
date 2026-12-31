import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import User
from app.schemas import UserCreate
from app.security import hash_password


def create_admin() -> None:
    parser = argparse.ArgumentParser(description="Create an administrator account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--username", required=True)
    parser.add_argument("--first-name", default="")
    parser.add_argument("--last-name", default="")
    args = parser.parse_args()
    password = getpass("Password: ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match")
    try:
        data = UserCreate(
            email=args.email,
            username=args.username,
            first_name=args.first_name,
            last_name=args.last_name,
            password=password,
        )
    except ValidationError as exc:
        raise SystemExit(str(exc.errors(include_input=False))) from exc
    with Session(get_engine()) as db:
        user = User(
            **data.model_dump(exclude={"password"}),
            hashed_password=hash_password(data.password),
            is_admin=True,
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise SystemExit("A user with that email or username already exists") from exc
    print("Administrator created")
