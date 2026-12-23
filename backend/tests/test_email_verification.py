"""S7-01: registration emails a single-use verification link; only its hash is stored."""

import smtplib
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import boto3
from botocore.stub import Stubber

from app import account_tokens, mail, models
from tests.base import ApiTestCase

PASSWORD = "long-test-password"


class EmailVerificationTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.enterContext(patch.object(mail, "send", lambda to, subject, body: self.sent.append((to, body))))
        self.headers = {}
        for name in ("maya", "jin"):
            credentials = {"email": f"{name}@example.com", "password": PASSWORD}
            self.assertEqual(self.client.post("/users", json={"username": name, **credentials}).status_code, 201)
            token = self.client.post("/login", json=credentials).json()["access_token"]
            self.headers[name] = {"Authorization": f"Bearer {token}"}

    def token_for(self, email):
        body = [body for to, body in self.sent if to == email][-1]
        return body.split("#token=")[1].split()[0]

    def me(self, user="maya"):
        return self.client.get("/users/me", headers=self.headers[user]).json()

    def verify(self, token):
        return self.client.post("/email-verification", json={"token": token})

    def test_link_verifies_once_and_only_that_account(self):
        self.assertFalse(self.me()["email_verified"])
        token = self.token_for("maya@example.com")
        self.assertIn("/verify-email#token=", self.sent[0][1])
        self.assertEqual(self.verify(token).status_code, 204)
        self.assertTrue(self.me()["email_verified"])
        self.assertFalse(self.me("jin")["email_verified"])
        reused = self.verify(token)
        self.assertEqual(reused.status_code, 400)
        self.assertEqual(reused.json()["detail"], "This link is invalid or has expired")

    def test_invalid_body_never_echoes_the_token(self):
        token = self.token_for("maya@example.com")
        response = self.client.post("/email-verification", json={"token": token, "extra": 1})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(token, response.text)

    def test_only_the_hash_is_stored(self):
        token = self.token_for("maya@example.com")
        with self.session_factory() as db:
            hashes = [row.token_hash for row in db.query(models.AccountToken)]
        self.assertNotIn(token, hashes)
        self.assertIn(account_tokens.digest(token), hashes)

    def test_expired_or_wrong_purpose_token_fails(self):
        token = self.token_for("maya@example.com")
        with self.session_factory() as db:
            db.query(models.AccountToken).update({"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
            db.commit()
            self.assertIsNone(account_tokens.use(db, token, "reset"))
        self.assertEqual(self.verify(token).status_code, 400)
        self.assertEqual(self.verify("x" * 43).status_code, 400)
        self.assertFalse(self.me()["email_verified"])

    def test_resend_is_limited_and_refused_once_verified(self):
        for _ in range(3):
            self.assertEqual(self.client.post("/users/me/verification", headers=self.headers["maya"]).status_code, 202)
        limited = self.client.post("/users/me/verification", headers=self.headers["maya"])
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Retry-After", limited.headers)
        self.assertEqual(self.verify(self.token_for("maya@example.com")).status_code, 204)
        self.assertEqual(self.client.post("/users/me/verification", headers=self.headers["maya"]).status_code, 409)
        self.assertEqual(self.client.post("/users/me/verification").status_code, 401)

    def test_deleting_the_account_removes_its_tokens(self):
        response = self.client.post(
            "/users/me/delete", headers=self.headers["maya"], json={"username": "maya", "password": PASSWORD}
        )
        self.assertEqual(response.status_code, 204)
        with self.session_factory() as db:
            self.assertEqual(db.query(models.AccountToken).count(), 1)


class MailSendTests(ApiTestCase):
    def test_failed_delivery_is_logged_without_the_body_and_registration_succeeds(self):
        with patch.dict("os.environ", {"SMTP_HOST": "127.0.0.1", "SMTP_PORT": "1"}), \
                patch.object(smtplib, "SMTP", side_effect=ConnectionRefusedError()), \
                self.assertLogs("app.mail", "ERROR") as logs:
            response = self.client.post(
                "/users", json={"username": "maya", "email": "maya@example.com", "password": PASSWORD}
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(logs.output, ["ERROR:app.mail:Email delivery failed: ConnectionRefusedError"])

    def test_ses_sends_one_plain_text_message(self):
        client = boto3.client("sesv2", region_name="ap-southeast-1", aws_access_key_id="x", aws_secret_access_key="x")
        expected = {
            "FromEmailAddress": "Threadnest <hi@example.com>",
            "Destination": {"ToAddresses": ["maya@example.com"]},
            "Content": {"Simple": {
                "Subject": {"Data": "Hi", "Charset": "UTF-8"}, "Body": {"Text": {"Data": "Body", "Charset": "UTF-8"}},
            }},
        }
        with patch.dict("os.environ", {"SES_FROM": "Threadnest <hi@example.com>"}), \
                patch.object(mail, "ses_client", return_value=client), Stubber(client) as stub:
            stub.add_response("send_email", {"MessageId": "1"}, expected)
            mail.send("maya@example.com", "Hi", "Body")
            stub.assert_no_pending_responses()

    def test_ses_failure_logs_neither_the_address_nor_the_body(self):
        client = boto3.client("sesv2", region_name="ap-southeast-1", aws_access_key_id="x", aws_secret_access_key="x")
        with patch.dict("os.environ", {"SES_FROM": "hi@example.com"}), \
                patch.object(mail, "ses_client", return_value=client), Stubber(client) as stub, \
                self.assertLogs("app.mail", "ERROR") as logs:
            stub.add_client_error("send_email", "MessageRejected", "Email address is not verified: maya@example.com")
            mail.send("maya@example.com", "Hi", "secret-token")
        self.assertEqual(logs.output, ["ERROR:app.mail:Email delivery failed: MessageRejected"])
