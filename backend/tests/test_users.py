import unittest
from unittest.mock import patch

from sqlalchemy.exc import IntegrityError

from app import models
from app.database import get_db
from app.main import app
from app.security import verify_password
from tests.base import ApiTestCase


class RegistrationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.payload = {
            "username": "Alice_123",
            "email": "Alice@Example.com",
            "password": "  a-long-password  ",
        }

    def register(self, **changes):
        return self.client.post("/users", json={**self.payload, **changes})

    def test_registers_and_hashes_password_without_returning_secrets(self):
        response = self.register()
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()
        self.assertEqual(set(data), {"id", "username", "email", "created_at", "picture_id", "is_operator", "email_verified", "is_private"})
        self.assertEqual(data["username"], "alice_123")
        self.assertEqual(data["email"], "alice@example.com")
        self.assertTrue(data["created_at"])
        with self.session_factory() as session:
            user = session.query(models.User).one()
            self.assertEqual(user.id, data["id"])
            self.assertTrue(user.password_hash.startswith("$argon2id$"))
            self.assertTrue(verify_password(self.payload["password"], user.password_hash))
            self.assertFalse(verify_password(self.payload["password"].strip(), user.password_hash))

    def test_case_variants_of_either_identifier_conflict(self):
        self.assertEqual(self.register().status_code, 201)
        for changes in (
            {"username": "ALICE_123", "email": "other@example.com"},
            {"username": "other_user", "email": "ALICE@EXAMPLE.COM"},
        ):
            with self.subTest(changes=changes):
                response = self.register(**changes)
                self.assertEqual(response.status_code, 409, response.text)
                self.assertEqual(response.json(), {"detail": "Account already exists"})

    def test_validation_rejects_bad_inputs_without_echoing_passwords(self):
        cases = [
            {"username": "ab"}, {"username": "a" * 31},
            {"username": "has space"}, {"username": "álîce"},
            {"email": "invalid"}, {"password": "tiny-secret"},
            {"password": "x" * 129}, {"password": 123456789012},
            {"password": " " * 12}, {"username": "alice\n"},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                response = self.register(**changes)
                self.assertEqual(response.status_code, 422, response.text)
                for error in response.json()["detail"]:
                    self.assertNotIn("input", error)
                password = changes.get("password", self.payload["password"])
                self.assertNotIn(str(password), response.text)

    def test_exact_length_boundaries_are_accepted(self):
        for length in (12, 128):
            with self.subTest(length=length):
                self.assertEqual(self.register(
                    username="a" * (3 if length == 12 else 30),
                    email=f"alice{length}@example.com", password="x" * length,
                ).status_code, 201)

    def test_database_enforces_uniqueness_and_failure_rolls_back(self):
        self.assertEqual(self.register().status_code, 201)
        for changes in ({"email": "other@example.com"}, {"username": "other"}):
            with self.subTest(changes=changes), self.session_factory() as session:
                session.add(models.User(
                    username=changes.get("username", "alice_123"),
                    email=changes.get("email", "alice@example.com"), password_hash="unused",
                ))
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
                self.assertEqual(session.query(models.User).count(), 1)

    def test_unique_insert_failure_rolls_back_and_returns_conflict(self):
        import sqlite3
        with self.session_factory() as session:
            app.dependency_overrides[get_db] = lambda: session
            original = sqlite3.IntegrityError("UNIQUE constraint failed: users.email")
            original.sqlite_errorcode = sqlite3.SQLITE_CONSTRAINT_UNIQUE
            failure = IntegrityError("INSERT", {}, original)
            with patch.object(session, "commit", side_effect=failure), patch.object(session, "rollback", wraps=session.rollback) as rollback:
                response = self.register()
                self.assertEqual(response.status_code, 409)
                rollback.assert_called_once()
            self.assertEqual(session.query(models.User).count(), 0)

    def test_unrelated_integrity_failure_is_not_a_conflict(self):
        import sqlite3
        with self.session_factory() as session:
            app.dependency_overrides[get_db] = lambda: session
            failure = IntegrityError("INSERT", {}, sqlite3.IntegrityError("NOT NULL constraint failed: users.password_hash"))
            with patch.object(session, "commit", side_effect=failure), patch.object(session, "rollback", wraps=session.rollback) as rollback:
                with self.assertRaises(IntegrityError):
                    self.register()
                rollback.assert_called_once()

    def test_existing_root_route_still_works(self):
        self.assertEqual(self.client.get("/").json(), {"message": "Hello World"})


if __name__ == "__main__":
    unittest.main()
