"""Opt-in migration and concurrency tests in a disposable schema of the configured PostgreSQL DB."""
import os
import threading
import unittest
from uuid import uuid4

from alembic import command
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from app.database import engine as application_engine
from app import account_tokens, models
from app.rate_limits import hit
from app.routers.posts import add_like, insert_once, set_photos
from app.routers.users import approve, member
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

    def race(self, write, table):
        """Run write() twice at once; the second waits on the first's uncommitted row, then adds nothing."""
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (11, 'bobby', 'bobby@example.com', 'hash')"))
            connection.execute(text("INSERT INTO posts (id, title, content, author_id) VALUES (20, 'race', 'once', 10)"))
        errors = []

        def second():
            try:
                with Session(self.engine) as session:
                    write(session)
                    session.commit()
            except Exception as error:  # surfaced by the assertion below
                errors.append(error)

        with Session(self.engine) as first:
            write(first)
            racer = threading.Thread(target=second)
            racer.start()
            racer.join(0.5)
            self.assertTrue(racer.is_alive())
            first.commit()
        racer.join(10)
        self.assertFalse(racer.is_alive())
        self.assertEqual(errors, [])
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one(), 1)

    def test_racing_likes_add_one_row_and_one_activity(self):
        self.race(lambda session: add_like(session, 11, 20, 10), "likes")
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT count(*) FROM activities")).scalar_one(), 1)

    def test_racing_retries_of_one_comment_add_one_row(self):
        self.race(
            lambda session: insert_once(
                session, models.Comment, post_id=20, author_id=10, content="once", client_id="retry-0001"
            ),
            "comments",
        )

    def test_racing_follows_add_one_row(self):
        self.race(lambda session: insert_once(session, models.Follow, follower_id=10, followed_id=11), "follows")

    def test_concurrent_attempts_never_pass_the_limit(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
        start, outcomes = threading.Barrier(10), []

        def attempt():
            with Session(self.engine) as session:
                start.wait()
                try:
                    hit(session, "login:email:race@example.com", (3, 60))
                    outcomes.append(200)
                except HTTPException as error:
                    outcomes.append(error.status_code)

        threads = [threading.Thread(target=attempt) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(sorted(outcomes), [200] * 3 + [429] * 7)
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT hits FROM rate_limits")).scalar_one(), 10)

    def test_concurrent_uses_of_one_link_have_one_winner(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
        with Session(self.engine) as session:
            token = account_tokens.issue(session, 10, "reset", account_tokens.RESET_LIFETIME)
            session.commit()
        start, winners = threading.Barrier(10), []

        def attempt():
            with Session(self.engine) as session:
                start.wait()
                winners.append(account_tokens.use(session, token, "reset"))
                session.commit()

        threads = [threading.Thread(target=attempt) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(sorted(winners, key=str), [10] + [None] * 9)

    def test_concurrent_posts_claiming_one_photo_have_one_winner(self):
        photo_id = "a" * 32
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
            connection.execute(text(f"INSERT INTO post_photos (id, owner_id, width, height) VALUES ('{photo_id}', 10, 1, 1)"))
        start, outcomes = threading.Barrier(10), []

        def attempt():
            with Session(self.engine) as session:
                post = models.Post(title="t", content="c", author_id=10)
                session.add(post)
                session.flush()
                start.wait()
                try:
                    set_photos(session, post, [photo_id])
                    session.commit()
                    outcomes.append(True)
                except HTTPException:
                    session.rollback()
                    outcomes.append(False)

        threads = [threading.Thread(target=attempt) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(sorted(outcomes), [False] * 9 + [True])
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT count(*) FROM posts")).scalar_one(), 1)
            self.assertIsNotNone(connection.execute(text("SELECT post_id FROM post_photos")).scalar_one())

    def test_concurrent_approvals_of_one_request_add_one_follow(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash, is_private) VALUES (10, 'alice', 'alice@example.com', 'hash', true)"))
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (11, 'bobby', 'bobby@example.com', 'hash')"))
            connection.execute(text("INSERT INTO follow_requests (requester_id, owner_id) VALUES (11, 10)"))
            connection.execute(text("INSERT INTO activities (recipient_id, actor_id, kind) VALUES (10, 11, 'follow_request')"))
        start, outcomes = threading.Barrier(10), []

        def attempt():
            with Session(self.engine) as session:
                start.wait()
                outcomes.append(approve(session, 10, 11))
                session.commit()

        threads = [threading.Thread(target=attempt) for _ in range(10)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(10)
        self.assertEqual(sorted(outcomes), [False] * 9 + [True])
        with self.engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT count(*) FROM follows")).scalar_one(), 1)
            self.assertEqual(connection.execute(text("SELECT count(*) FROM follow_requests")).scalar_one(), 0)
            self.assertEqual(connection.execute(text("SELECT kind FROM activities")).scalars().all(), ["follow"])

    def test_two_members_following_each_other_at_once_do_not_deadlock(self):
        with self.engine.begin() as connection:
            command.upgrade(migration_config(connection), "head")
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (10, 'alice', 'alice@example.com', 'hash')"))
            connection.execute(text("INSERT INTO users (id, username, email, password_hash) VALUES (11, 'bobby', 'bobby@example.com', 'hash')"))
        with Session(self.engine) as alice, Session(self.engine) as bobby:
            for session in (alice, bobby):
                session.execute(text("SET LOCAL lock_timeout = '2s'"))
            member("bobby", alice, lock=True)
            member("alice", bobby, lock=True)
            # Each insert checks that the row the other one holds still exists.
            self.assertTrue(insert_once(alice, models.Follow, follower_id=10, followed_id=11))
            self.assertTrue(insert_once(bobby, models.Follow, follower_id=11, followed_id=10))
            alice.commit()
            bobby.commit()
