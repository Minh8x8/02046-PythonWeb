from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from alembic import command


def test_migrations_match_models_and_round_trip(engine: Engine) -> None:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.check(config)
        command.downgrade(config, "base")
        assert inspect(connection).get_table_names() == ["alembic_version"]
        types = (
            connection.execute(
                text(
                    "SELECT typname FROM pg_type JOIN pg_namespace n ON n.oid = typnamespace "
                    "WHERE n.nspname = current_schema() AND typtype = 'e'"
                )
            )
            .scalars()
            .all()
        )
        assert types == []
        command.upgrade(config, "head")
        assert set(inspect(connection).get_table_names()) == {
            "alembic_version",
            "users",
            "companies",
            "tasks",
        }
        command.check(config)


@pytest.mark.parametrize("rating", [-0.01, 5.01])
def test_postgresql_rejects_out_of_range_ratings(engine: Engine, rating: float) -> None:
    with pytest.raises(IntegrityError), engine.begin() as connection:
        connection.execute(
            text("INSERT INTO companies (name, rating) VALUES ('Invalid', :rating)"),
            {"rating": rating},
        )
