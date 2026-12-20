"""Opt-in migration and concurrency tests in a disposable schema of the configured PostgreSQL DB."""
import os
import threading
import unittest
from uuid import uuid4

from alembic import command
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.database import engine as application_engine
from app.routers.posts import add_like
from tests import test_migrations
from tests.support import migration_config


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

    def test_racing_likes_add_one_row(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
            connection.execute(text("INSERT INTO posts (id, title, content, author_id) VALUES (20, 'race', 'once', 10)"))
        errors = []

        def second_like():
            try:
                with Session(self.engine) as session:
                    add_like(session, 10, 20)
                    session.commit()
            except Exception as error:  # surfaced by the assertion below
                errors.append(error)

        with Session(self.engine) as first:
            add_like(first, 10, 20)
            racer = threading.Thread(target=second_like)
            racer.start()
            # The second insert waits on the first's uncommitted row instead of failing.
            racer.join(0.5)
            self.assertTrue(racer.is_alive())
            first.commit()
        racer.join(10)
        self.assertFalse(racer.is_alive())
        self.assertEqual(errors, [])
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT count(*) FROM likes")).scalar_one(), 1)
