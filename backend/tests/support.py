from pathlib import Path

from alembic.config import Config


BACKEND = Path(__file__).resolve().parents[1]


def migration_config(connection):
    config = Config(str(BACKEND / "alembic.ini"))
    config.attributes["connection"] = connection
    return config
