import tempfile
import unittest
from unittest.mock import patch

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
            self.assertEqual(connection.execute(text("SELECT id, username, email, password_hash, created_at FROM users")).all(), user_before)
            command.downgrade(migration_config(connection), "0001")
            self.assertEqual(connection.execute(text("SELECT * FROM posts")).all(), before)
            command.upgrade(migration_config(connection), "head")
            self.assertEqual(connection.execute(text("SELECT count(*) FROM posts")).scalar_one(), 1)

    def test_likes_migration_keeps_existing_posts_and_downgrades(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0003")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
            connection.execute(text("INSERT INTO posts (id, title, content, author_id) VALUES (20, 'before likes', 'kept', 10)"))
            command.upgrade(migration_config(connection), "head")
            self.assertEqual(connection.execute(text("SELECT count(*) FROM likes")).scalar_one(), 0)
            connection.execute(text("INSERT INTO likes (user_id, post_id) VALUES (10, 20)"))
            with self.assertRaises(IntegrityError), connection.begin_nested():
                connection.execute(text("INSERT INTO likes (user_id, post_id) VALUES (10, 20)"))
            command.downgrade(migration_config(connection), "0003")
            self.assertNotIn("likes", inspect(connection).get_table_names())
            self.assertEqual(connection.execute(text("SELECT content FROM posts WHERE id = 20")).scalar_one(), "kept")

    def test_comments_migration_keeps_existing_posts_open_and_downgrades(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0004")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
            connection.execute(text("INSERT INTO posts (id, title, content, author_id) VALUES (20, 'before comments', 'kept', 10)"))
            command.upgrade(migration_config(connection), "head")
            self.assertTrue(connection.execute(text("SELECT comments_open FROM posts WHERE id = 20")).scalar_one())
            self.assertEqual(connection.execute(text("SELECT count(*) FROM comments")).scalar_one(), 0)
            insert = text("INSERT INTO comments (post_id, author_id, content, client_id) VALUES (20, 10, 'hi', 'key-0001')")
            connection.execute(insert)
            with self.assertRaises(IntegrityError), connection.begin_nested():
                connection.execute(insert)
            command.downgrade(migration_config(connection), "0004")
            self.assertNotIn("comments", inspect(connection).get_table_names())
            self.assertNotIn("comments_open", {c["name"] for c in inspect(connection).get_columns("posts")})
            self.assertEqual(connection.execute(text("SELECT content FROM posts WHERE id = 20")).scalar_one(), "kept")

    def test_follows_migration_enforces_one_direction_once_and_downgrades(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0005")
            for user_id, name in ((10, "alice"), (11, "bobby")):
                connection.execute(text(
                    f"INSERT INTO users (id, username, email, password_hash) VALUES ({user_id}, '{name}', '{name}@example.com', 'hash')"
                ))
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO follows (follower_id, followed_id) VALUES (10, 11)"))
            connection.execute(text("INSERT INTO follows (follower_id, followed_id) VALUES (11, 10)"))
            for duplicate in ("(10, 11)", "(10, 10)"):
                with self.assertRaises(IntegrityError), connection.begin_nested():
                    connection.execute(text(f"INSERT INTO follows (follower_id, followed_id) VALUES {duplicate}"))
            command.downgrade(migration_config(connection), "0005")
            self.assertNotIn("follows", inspect(connection).get_table_names())
            self.assertEqual(connection.execute(text("SELECT count(*) FROM users")).scalar_one(), 2)

    def test_activity_migration_backfills_existing_actions_as_read_and_downgrades(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0006")
            for user_id, name in ((10, "alice"), (11, "bobby")):
                connection.execute(text(
                    f"INSERT INTO users (id, username, email, password_hash) VALUES ({user_id}, '{name}', '{name}@example.com', 'hash')"
                ))
            connection.execute(text("INSERT INTO posts (id, title, content, author_id) VALUES (20, 'mine', 'kept', 10)"))
            connection.execute(text("INSERT INTO posts (id, title, content) VALUES (21, 'legacy', 'no author')"))
            connection.execute(text("INSERT INTO follows (follower_id, followed_id) VALUES (11, 10)"))
            # Bobby likes and comments on Alice's post; Alice's own and the legacy post's add nothing.
            for user_id, post_id in ((11, 20), (10, 20), (11, 21)):
                connection.execute(text(f"INSERT INTO likes (user_id, post_id) VALUES ({user_id}, {post_id})"))
                connection.execute(text(
                    f"INSERT INTO comments (id, post_id, author_id, content, client_id) "
                    f"VALUES ({30 + user_id + post_id}, {post_id}, {user_id}, 'hi', 'key-{user_id}-{post_id}')"
                ))
            command.upgrade(migration_config(connection), "head")
            rows = connection.execute(text(
                "SELECT recipient_id, actor_id, kind, post_id, comment_id, read_at = created_at FROM activities ORDER BY id"
            )).all()
            self.assertEqual([tuple(row) for row in rows], [
                (10, 11, "follow", None, None, 1), (10, 11, "like", 20, None, 1), (10, 11, "comment", 20, 61, 1),
            ])
            with self.assertRaises(IntegrityError), connection.begin_nested():
                connection.execute(text("INSERT INTO activities (recipient_id, actor_id, kind) VALUES (10, 10, 'follow')"))
            connection.execute(text("DELETE FROM comments WHERE id = 61"))
            self.assertEqual(connection.execute(text("SELECT count(*) FROM activities")).scalar_one(), 2)
            command.downgrade(migration_config(connection), "0006")
            self.assertNotIn("activities", inspect(connection).get_table_names())
            self.assertEqual(connection.execute(text("SELECT count(*) FROM likes")).scalar_one(), 3)

    def test_first_publication_migration_marks_published_posts_and_downgrades(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0012")
            connection.execute(text("INSERT INTO posts (id, title, content, published) VALUES (20, 'out', 'kept', true), (21, 'draft', 'kept', false)"))
            command.upgrade(migration_config(connection), "head")
            rows = connection.execute(text("SELECT id, ever_published FROM posts ORDER BY id")).all()
            self.assertEqual([(row.id, bool(row.ever_published)) for row in rows], [(20, True), (21, False)])
            command.downgrade(migration_config(connection), "0012")
            self.assertNotIn("ever_published", {c["name"] for c in inspect(connection).get_columns("posts")})
            self.assertEqual(connection.execute(text("SELECT count(*) FROM posts")).scalar_one(), 2)

    def test_adopts_matching_legacy_database_and_preserves_rows(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0001")
            connection.execute(text("INSERT INTO posts (id, title, content) VALUES (20, 'legacy', 'unchanged')"))
            connection.exec_driver_sql("DROP TABLE alembic_version")
            adopt_database(connection)
            self.assertEqual(connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one(), "0013")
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

    def assert_rejects_changed_primary_key(self, table_name, replacement_columns):
        from alembic.operations import Operations
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "0001")
            connection.exec_driver_sql("DROP TABLE alembic_version")
            reflected = inspect(connection).get_pk_constraint(table_name)
            constraint_name = reflected["name"] or f"pk_{table_name}"
            operations = Operations(MigrationContext.configure(connection))
            with operations.batch_alter_table(
                table_name, naming_convention={"pk": "pk_%(table_name)s"}
            ) as batch:
                batch.drop_constraint(constraint_name, type_="primary")
                if replacement_columns:
                    batch.create_primary_key(constraint_name, replacement_columns)
            self.assertEqual(
                inspect(connection).get_pk_constraint(table_name)["constrained_columns"],
                replacement_columns,
            )
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'existing-hash')"))
            connection.execute(text("INSERT INTO posts (id, title, content) VALUES (20, 'legacy', 'unchanged')"))
            users_before = connection.execute(text("SELECT * FROM users")).all()
            posts_before = connection.execute(text("SELECT * FROM posts")).all()
            with patch("scripts.adopt_legacy_database.command.stamp") as stamp:
                with patch("scripts.adopt_legacy_database.command.upgrade") as upgrade:
                    with self.assertRaisesRegex(RuntimeError, "primary key.*refusing to stamp"):
                        adopt_database(connection)
                    stamp.assert_not_called()
                    upgrade.assert_not_called()
            self.assertFalse(inspect(connection).has_table("alembic_version"))
            self.assertNotIn("author_id", {column["name"] for column in inspect(connection).get_columns("posts")})
            self.assertEqual(connection.execute(text("SELECT * FROM users")).all(), users_before)
            self.assertEqual(connection.execute(text("SELECT * FROM posts")).all(), posts_before)

    def test_refuses_missing_posts_primary_key(self):
        self.assert_rejects_changed_primary_key("posts", [])

    def test_refuses_missing_users_primary_key(self):
        self.assert_rejects_changed_primary_key("users", [])

    def test_refuses_wrong_posts_primary_key(self):
        self.assert_rejects_changed_primary_key("posts", ["title"])

    def test_refuses_wrong_users_primary_key(self):
        self.assert_rejects_changed_primary_key("users", ["username"])

    def test_refuses_composite_posts_primary_key(self):
        self.assert_rejects_changed_primary_key("posts", ["id", "title"])

    def test_refuses_composite_users_primary_key(self):
        self.assert_rejects_changed_primary_key("users", ["id", "username"])
