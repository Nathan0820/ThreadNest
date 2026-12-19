import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


def database_url(environment=None):
    """Use separate host/user settings on ECS; passwords stay in PGPASSWORD."""
    environment = os.environ if environment is None else environment
    if environment.get("DATABASE_URL"):
        return environment["DATABASE_URL"]
    if environment.get("DB_HOST"):
        return URL.create(
            "postgresql+psycopg2",
            username=environment["DB_USER"],
            host=environment["DB_HOST"],
            port=int(environment.get("DB_PORT", "5432")),
            database=environment.get("DB_NAME", "threadnest"),
        )
    return "postgresql+psycopg2://localhost/threadnest"


SQLALCHEMY_DATABASE_URL = database_url()
engine_options = {"pool_pre_ping": True}
if str(SQLALCHEMY_DATABASE_URL).startswith("postgresql"):
    engine_options.update(
        pool_timeout=5,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000"},
    )
engine = create_engine(SQLALCHEMY_DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
