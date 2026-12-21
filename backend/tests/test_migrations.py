"""Models and migrations must describe the same schema."""

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi import FastAPI

from app.db import Base


async def test_models_match_migrations(app: FastAPI) -> None:
    # If someone changes a model but forgets `alembic revision --autogenerate`,
    # this list is not empty and the test fails.
    def diff(connection):
        context = MigrationContext.configure(connection)
        return compare_metadata(context, Base.metadata)

    async with app.state.engine.connect() as connection:
        differences = await connection.run_sync(diff)

    assert differences == []
