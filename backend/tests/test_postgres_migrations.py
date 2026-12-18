"""Opt-in migration tests in a disposable schema of the configured PostgreSQL DB."""
import os
import unittest
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app.database import engine as application_engine
from tests import test_migrations


@unittest.skipUnless(os.environ.get("TEST_POSTGRES_MIGRATIONS") == "1", "PostgreSQL integration is opt-in")
class PostgreSQLMigrationTests(test_migrations.MigrationTests):
    def setUp(self):
        if application_engine.dialect.name != "postgresql":
            self.skipTest("Configured database is not PostgreSQL")
        schema = "threadnest_test_" + uuid4().hex
        administration = create_engine(application_engine.url)
        self.addCleanup(administration.dispose)
        with administration.begin() as connection:
            connection.execute(CreateSchema(schema))

        def drop_schema():
            with administration.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))

        self.addCleanup(drop_schema)
        self.engine = create_engine(application_engine.url, connect_args={"options": f"-csearch_path={schema}"})
        self.addCleanup(self.engine.dispose)
