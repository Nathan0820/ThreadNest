"""S7-02: password recovery through a verified email, with single-use 30-minute links."""

import threading
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app import mail, models
from tests.base import ApiTestCase

PASSWORD = "long-test-password"
NEW_PASSWORD = "brand-new-password"


class PasswordRecoveryTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.enterContext(patch.object(mail, "send", lambda to, subject, body: self.sent.append((to, subject, body))))
        self.headers = {}
        for name in ("maya", "jin", "omar"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}
        with self.session_factory() as db:
            db.query(models.User).filter(models.User.username.in_(["maya", "jin"])).update(
                {"email_verified_at": datetime.now(timezone.utc)}, synchronize_session=False
            )
            db.commit()
        self.sent.clear()

    def recover(self, email):
        return self.client.post("/password-recovery", json={"email": email})

    def reset_link(self):
        recovery = self.recover("Maya@Example.com")
        self.assertEqual(recovery.status_code, 202)
        to, subject, body = self.sent[-1]
        self.assertEqual(to, "maya@example.com")
        self.assertIn("/reset-password#token=", body)
        return body.split("#token=")[1].split()[0]

    def reset(self, token, password=NEW_PASSWORD):
        return self.client.post("/password-reset", json={"token": token, "password": password})

    def login(self, email, password):
        return self.client.post("/login", json={"email": email, "password": password}).status_code

    def test_reset_changes_password_ends_old_sessions_and_leaves_others_alone(self):
        token = self.reset_link()
        response = self.reset(token)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"email": "maya@example.com"})
        self.assertEqual(self.client.get("/users/me", headers=self.headers["maya"]).status_code, 401)
        self.assertEqual(self.login("maya@example.com", PASSWORD), 401)
        self.assertEqual(self.login("maya@example.com", NEW_PASSWORD), 200)
        self.assertEqual(self.client.get("/users/me", headers=self.headers["jin"]).status_code, 200)
        self.assertEqual(self.login("jin@example.com", PASSWORD), 200)

    def test_link_works_once_and_other_open_links_are_cancelled(self):
        first, second = self.reset_link(), self.reset_link()
        self.assertEqual(self.reset(second).status_code, 200)
        for token in (second, first):
            response = self.reset(token, "another-long-password")
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["detail"], "This link is invalid or has expired")
        self.assertEqual(self.login("maya@example.com", NEW_PASSWORD), 200)

    def test_expired_link_and_verify_token_are_refused(self):
        token = self.reset_link()
        with self.session_factory() as db:
            db.query(models.AccountToken).update({"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
            db.commit()
        self.assertEqual(self.reset(token).status_code, 400)
        self.client.post("/users/me/verification", headers=self.headers["omar"])
        verify_token = self.sent[-1][2].split("#token=")[1].split()[0]
        self.assertEqual(self.reset(verify_token).status_code, 400)
        self.assertEqual(self.login("omar@example.com", PASSWORD), 200)

    def test_unknown_unverified_and_real_emails_get_the_same_answer(self):
        answers = [self.recover(email) for email in ("maya@example.com", "omar@example.com", "nobody@example.com")]
        self.assertEqual({(a.status_code, a.text) for a in answers}, {(answers[0].status_code, answers[0].text)})
        self.assertEqual([to for to, _, _ in self.sent], ["maya@example.com"])

    def test_recovery_is_limited_per_email(self):
        for _ in range(3):
            self.assertEqual(self.recover("maya@example.com").status_code, 202)
        limited = self.recover("MAYA@example.com")
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Retry-After", limited.headers)
        self.assertEqual(self.recover("jin@example.com").status_code, 202)

    def test_reset_clears_earlier_failed_sign_ins(self):
        for _ in range(5):
            self.login("maya@example.com", "wrong-password-x")
        self.assertEqual(self.login("maya@example.com", PASSWORD), 429)
        self.assertEqual(self.reset(self.reset_link()).status_code, 200)
        self.assertEqual(self.login("maya@example.com", NEW_PASSWORD), 200)

    def test_errors_never_echo_the_password_or_token(self):
        token = self.reset_link()
        for body in ({"token": token, "password": "Zq9x7"}, {"token": token, "password": NEW_PASSWORD, "x": 1}):
            response = self.client.post("/password-reset", json=body)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(token, response.text)
            self.assertNotIn(body["password"], response.text)
        self.assertEqual(self.reset(token, " " * 12).status_code, 422)

    def test_concurrent_resets_with_one_token_have_one_winner(self):
        token = self.reset_link()
        barrier, results = threading.Barrier(2), []

        def attempt(password):
            barrier.wait()
            results.append(self.reset(token, password).status_code)

        threads = [threading.Thread(target=attempt, args=(p,)) for p in ("first-long-password", "second-long-password")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(results), [200, 400])
