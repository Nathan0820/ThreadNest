"""Verify and migrate the pre-Alembic schema without resetting data."""
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from app.database import engine


def adopt_database(connection):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["connection"] = connection
    if inspect(connection).has_table("alembic_version"):
        raise RuntimeError("Database already uses Alembic; run alembic upgrade head instead")
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        connection.exec_driver_sql("LOCK TABLE users, posts IN ACCESS EXCLUSIVE MODE")
    baseline = ScriptDirectory.from_config(config).get_revision("0001").module.baseline_metadata()
    # Alembic autogeneration does not reliably report primary-key differences.
    inspector = inspect(connection)
    for table in baseline.sorted_tables:
        if not inspector.has_table(table.name):
            raise RuntimeError(
                f"Legacy table {table.name} is missing; refusing to stamp or change it"
            )
        expected = [column.name for column in table.primary_key.columns]
        actual = inspector.get_pk_constraint(table.name).get("constrained_columns") or []
        if actual != expected:
            raise RuntimeError(
                f"Legacy {table.name} primary key does not match the baseline; "
                "refusing to stamp or change it"
            )
    differences = compare_metadata(MigrationContext.configure(connection, opts={"compare_server_default": True}), baseline)
    if differences:
        raise RuntimeError("Database does not match the legacy baseline; refusing to stamp or change it")
    command.stamp(config, "0001")
    command.upgrade(config, "head")


if __name__ == "__main__":
    with engine.begin() as connection:
        adopt_database(connection)
    print("Verified legacy schema and upgraded to the latest revision; existing rows preserved.")
