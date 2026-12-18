import tempfile
import unittest

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

from app.database import Base
from app import models  # Register metadata for schema comparison.

from tests.support import migration_config
from scripts.adopt_legacy_database import adopt_database


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.engine = create_engine(f"sqlite:///{self.directory}/test.sqlite")
        self.addCleanup(self.engine.dispose)
        event.listen(self.engine, "connect", lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"))

    def test_fresh_schema_matches_models_and_enforces_author_foreign_key(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            self.assertEqual(compare_metadata(MigrationContext.configure(connection), Base.metadata), [])
            self.assertIn("author_id", {c["name"] for c in inspect(connection).get_columns("posts")})
            with self.assertRaises(IntegrityError):
                connection.execute(text("INSERT INTO posts (title, content, author_id) VALUES ('a', 'b', 9999)"))

    def test_upgrade_and_downgrade_preserve_legacy_data(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0001")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'existing-hash')"))
            connection.execute(text("INSERT INTO posts (id, title, content, published) VALUES (20, 'legacy', 'keep me', true)"))
            before = connection.execute(text("SELECT * FROM posts")).all()
            user_before = connection.execute(text("SELECT * FROM users")).all()
            command.upgrade(migration_config(connection), "head")
            self.assertEqual(connection.execute(text("SELECT id, title, content, published, created_at FROM posts")).all(), before)
            self.assertIsNone(connection.execute(text("SELECT author_id FROM posts")).scalar_one())
            self.assertEqual(connection.execute(text("SELECT * FROM users")).all(), user_before)
            command.downgrade(migration_config(connection), "0001")
            self.assertEqual(connection.execute(text("SELECT * FROM posts")).all(), before)
            command.upgrade(migration_config(connection), "head")
            self.assertEqual(connection.execute(text("SELECT count(*) FROM posts")).scalar_one(), 1)

    def test_adopts_matching_legacy_database_and_preserves_rows(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0001")
            connection.execute(text("INSERT INTO posts (id, title, content) VALUES (20, 'legacy', 'unchanged')"))
            connection.exec_driver_sql("DROP TABLE alembic_version")
            adopt_database(connection)
            self.assertEqual(connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one(), "0002")
            self.assertEqual(connection.execute(text("SELECT content FROM posts WHERE id = 20")).scalar_one(), "unchanged")
            with self.assertRaisesRegex(RuntimeError, "already uses Alembic"):
                adopt_database(connection)

    def test_refuses_to_stamp_mismatched_schema(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0001")
            connection.exec_driver_sql("DROP TABLE alembic_version")
            connection.exec_driver_sql("ALTER TABLE posts ADD COLUMN unexpected INTEGER")
            with self.assertRaisesRegex(RuntimeError, "refusing to stamp"):
                adopt_database(connection)
            self.assertFalse(inspect(connection).has_table("alembic_version"))
            self.assertNotIn("author_id", {c["name"] for c in inspect(connection).get_columns("posts")})

    def test_cannot_delete_an_author_with_posts(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
            connection.execute(text("INSERT INTO posts (title, content, author_id) VALUES ('owned', 'retained', 10)"))
            with self.assertRaises(IntegrityError):
                connection.execute(text("DELETE FROM users WHERE id = 10"))

    def test_refuses_to_stamp_legacy_schema_with_changed_defaults(self):
        from alembic.operations import Operations
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0001")
            connection.exec_driver_sql("DROP TABLE alembic_version")
            with Operations(MigrationContext.configure(connection)).batch_alter_table("posts") as batch:
                batch.alter_column("created_at", server_default=None)
            with self.assertRaisesRegex(RuntimeError, "refusing to stamp"):
                adopt_database(connection)
            self.assertFalse(inspect(connection).has_table("alembic_version"))
