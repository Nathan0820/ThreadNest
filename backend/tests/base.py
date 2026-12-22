import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db
from app.main import app
from app.storage import get_storage
from alembic import command
from tests.support import migration_config


TEST_SIGNING_KEY = "test-only-signing-key-never-use-in-production-123456"


class ApiTestCase(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        self.addCleanup(self.engine.dispose)
        self.session_factory = sessionmaker(bind=self.engine)
        self.media_root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, {"JWT_SECRET_KEY": TEST_SIGNING_KEY, "MEDIA_DIR": self.media_root}))
        os.environ.pop("MEDIA_BUCKET", None)
        get_storage.cache_clear()
        self.addCleanup(get_storage.cache_clear)
        event.listen(self.engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")

        def override_db():
            with self.session_factory() as session:
                yield session

        app.dependency_overrides[get_db] = override_db
        self.addCleanup(app.dependency_overrides.clear)
        self.client = self.enterContext(TestClient(app))
