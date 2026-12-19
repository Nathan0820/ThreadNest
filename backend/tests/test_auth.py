from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
import threading
import time
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import jwt

from app import models, security
from app.database import get_db
from app.main import app
from app.security import account_binding, verify_password
from tests.base import ApiTestCase, TEST_SIGNING_KEY


class AuthenticationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.credentials = {
            "email": "alice@example.com", "password": "  a-long-password  "
        }
        response = self.client.post(
            "/users", json={"username": "alice", **self.credentials}
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.user = response.json()

    def login(self, **changes):
        return self.client.post("/login", json={**self.credentials, **changes})

    def current_user(self, token):
        return self.client.get("/users/me", headers={"Authorization": f"Bearer {token}"})

    def signed_token(self, **changes):
        now = datetime.now(timezone.utc)
        with self.session_factory() as session:
            binding = account_binding(session.get(models.User, self.user["id"]).password_hash)
        claims = {
            "account": binding,
            "sub": str(self.user["id"]), "iat": now,
            "exp": now + timedelta(minutes=30),
            "iss": "social-api", "aud": "social-api", "token_type": "access",
            **changes,
        }
        return jwt.encode(claims, TEST_SIGNING_KEY, algorithm="HS256")

    def assert_unauthorized(self, response):
        self.assertEqual(response.status_code, 401, response.text)
        self.assertEqual(response.headers["www-authenticate"], "Bearer")

    def test_login_returns_expiring_token_and_current_user(self):
        response = self.login(email="ALICE@EXAMPLE.COM")
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(set(data), {"access_token", "token_type", "expires_in"})
        self.assertEqual(data["token_type"], "bearer")
        self.assertEqual(data["expires_in"], 1800)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["pragma"], "no-cache")
        claims = jwt.decode(
            data["access_token"], TEST_SIGNING_KEY,
            algorithms=["HS256"], audience="social-api", issuer="social-api",
        )
        self.assertEqual(claims["sub"], str(self.user["id"]))
        self.assertEqual(claims["exp"] - claims["iat"], 1800)
        self.assertEqual(claims["token_type"], "access")
        me = self.current_user(data["access_token"])
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json(), self.user)
        for secret in (self.credentials["password"], TEST_SIGNING_KEY, "password_hash"):
            self.assertNotIn(secret, response.text + me.text)
        self.assertEqual(set(claims), {"sub", "iat", "exp", "iss", "aud", "token_type", "account"})

    def test_wrong_password_and_unknown_account_have_identical_responses(self):
        wrong = self.login(password="incorrect-password")
        unknown = self.login(email="nobody@example.com")
        self.assert_unauthorized(wrong)
        self.assert_unauthorized(unknown)
        self.assertEqual(wrong.json(), unknown.json())
        self.assertEqual(wrong.json(), {"detail": "Incorrect email or password"})

    def test_unknown_account_still_verifies_a_password_hash(self):
        with patch("app.routers.auth.verify_password", wraps=verify_password) as verify:
            self.assert_unauthorized(self.login(email="nobody@example.com"))
            verify.assert_called_once()
            self.assertTrue(verify.call_args.args[1].startswith("$argon2id$"))

    def test_password_spaces_are_significant(self):
        self.assert_unauthorized(self.login(password=self.credentials["password"].strip()))

    def test_invalid_input_does_not_echo_passwords(self):
        for changes in (
            {"email": "not-an-email"}, {"password": ""},
            {"password": "x" * 129}, {"password": 123456789012},
        ):
            with self.subTest(changes=changes):
                response = self.login(**changes)
                self.assertEqual(response.status_code, 422, response.text)
                for error in response.json()["detail"]:
                    self.assertNotIn("input", error)
                self.assertNotIn(self.credentials["password"], response.text)
                self.assertNotIn("x" * 129, response.text)
        self.assertEqual(self.client.post("/login", json={}).status_code, 422)

    def test_missing_or_malformed_authorization_is_rejected(self):
        for headers in (
            {}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer"},
            {"Authorization": "Bearer not-a-token"},
        ):
            with self.subTest(headers=headers):
                self.assert_unauthorized(self.client.get("/users/me", headers=headers))

    def test_invalid_claims_are_rejected(self):
        now = datetime.now(timezone.utc)
        cases = [
            {"exp": now - timedelta(seconds=1)},
            {"iat": now + timedelta(minutes=5)},
            {"iss": "other-api"}, {"aud": "other-api"}, {"token_type": "refresh"},
            {"sub": "not-an-id"}, {"sub": "0"}, {"sub": "-1"},
            {"sub": "2147483648"}, {"sub": "9" * 100}, {"sub": "１"},
            {"sub": [1]}, {"exp": "invalid"},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                self.assert_unauthorized(self.current_user(self.signed_token(**changes)))

    def test_missing_required_claims_are_rejected(self):
        claims = jwt.decode(
            self.signed_token(), TEST_SIGNING_KEY, algorithms=["HS256"], audience="social-api"
        )
        for missing in ("sub", "iat", "exp", "iss", "aud", "token_type", "account"):
            with self.subTest(missing=missing):
                token = jwt.encode(
                    {key: value for key, value in claims.items() if key != missing},
                    TEST_SIGNING_KEY, algorithm="HS256",
                )
                self.assert_unauthorized(self.current_user(token))

    def test_wrong_key_algorithm_and_unsigned_tokens_are_rejected(self):
        claims = jwt.decode(
            self.signed_token(), TEST_SIGNING_KEY, algorithms=["HS256"], audience="social-api"
        )
        tokens = [
            jwt.encode(claims, "another-test-only-signing-key-123456789", algorithm="HS256"),
            jwt.encode(claims, TEST_SIGNING_KEY, algorithm="HS384"),
            jwt.encode(claims, "", algorithm="none"),
        ]
        for token in tokens:
            with self.subTest(token=token):
                self.assert_unauthorized(self.current_user(token))

    def test_deleted_user_cannot_use_existing_token(self):
        token = self.signed_token()
        with self.session_factory() as session:
            session.query(models.User).filter(models.User.id == self.user["id"]).delete()
            session.commit()
        self.assert_unauthorized(self.current_user(token))


class SigningConfigurationTests(unittest.TestCase):
    def test_startup_rejects_missing_short_or_blank_key_before_connecting_to_db(self):
        for environment in ({}, {"JWT_SECRET_KEY": "too-short"}, {"JWT_SECRET_KEY": " " * 40}):
            with self.subTest(environment=environment):
                with patch.dict(os.environ, environment, clear=True), patch("app.database.engine.connect") as create_tables:
                    with self.assertRaisesRegex(RuntimeError, "JWT_SECRET_KEY"):
                        with TestClient(app):
                            pass
                    create_tables.assert_not_called()


if __name__ == "__main__":
    unittest.main()


class PasswordHashConcurrencyTests(unittest.TestCase):
    def test_argon2_calls_are_capped_to_protect_task_memory(self):
        lock = threading.Lock()
        active = peak = 0

        def slow(*_args):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return True

        with patch.object(security._password_hash, "verify", side_effect=slow), \
                patch.object(security._password_hash, "hash", side_effect=slow):
            with ThreadPoolExecutor(max_workers=12) as pool:
                calls = [pool.submit(security.verify_password, "p", "h") for _ in range(6)]
                calls += [pool.submit(security.hash_password, "p") for _ in range(6)]
                self.assertTrue(all(call.result() for call in calls))
        self.assertEqual(peak, 2)

    def test_waiting_too_long_for_a_slot_returns_503(self):
        busy = threading.BoundedSemaphore(1)
        busy.acquire()
        with patch.object(security, "_hash_slots", busy), \
                patch.object(security, "HASH_WAIT_SECONDS", 0.01):
            with self.assertRaises(HTTPException) as caught:
                security.verify_password("p", security.DUMMY_PASSWORD_HASH)
        self.assertEqual(caught.exception.status_code, 503)


class PasswordCheckConnectionTests(ApiTestCase):
    """Queued Argon2 checks must not hold a pooled database connection."""

    def setUp(self):
        super().setUp()
        self.body = {"username": "alice", "email": "alice@example.com", "password": "long-test-password"}
        self.assertEqual(self.client.post("/users", json=self.body).status_code, 201)
        self.sessions = []

        def tracked_db():
            with self.session_factory() as session:
                self.sessions.append(session)
                yield session

        app.dependency_overrides[get_db] = tracked_db
        real_verify = security._password_hash.verify
        self.open_during_check = []

        def checking_verify(*args):
            self.open_during_check.append(any(s.in_transaction() for s in self.sessions))
            return real_verify(*args)

        self.enterContext(patch.object(security._password_hash, "verify", side_effect=checking_verify))

    def test_login_and_account_deletion_release_the_connection_before_hashing(self):
        login = {"email": self.body["email"], "password": self.body["password"]}
        self.assertEqual(self.client.post("/login", json={**login, "email": "nobody@example.com"}).status_code, 401)
        token = self.client.post("/login", json=login).json()["access_token"]
        deleted = self.client.post(
            "/users/me/delete",
            json={"username": "alice", "password": self.body["password"]},
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(deleted.status_code, 204, deleted.text)
        self.assertEqual(self.open_during_check, [False, False, False])
