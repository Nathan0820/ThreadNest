import os
from unittest.mock import patch

from fastapi import Request

from app import rate_limits
from tests.base import ApiTestCase

GATEWAY = "gateway-secret-for-tests-only-0123456789"


class RateLimitTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.clock = 1_000_000
        self.enterContext(patch("app.rate_limits.time.time", lambda: self.clock))
        for name in ("maya", "jin"):
            response = self.client.post(
                "/users", json={"username": name, "email": f"{name}@example.com", "password": "a-long-password"}
            )
            self.assertEqual(response.status_code, 201, response.text)

    def login(self, email="maya@example.com", password="a-long-password", **headers):
        return self.client.post("/login", json={"email": email, "password": password}, headers=headers)

    def test_failed_sign_ins_are_limited_per_email_then_recover(self):
        for _ in range(5):
            self.assertEqual(self.login(password="wrong-password").status_code, 401)
        blocked = self.login(email="MAYA@example.com")
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.headers["Retry-After"], "900")
        self.assertNotIn("a-long-password", blocked.text)
        self.assertEqual(self.login(email="jin@example.com").status_code, 200)  # other accounts unaffected
        self.clock += 900
        self.assertEqual(self.login().status_code, 200)

    def test_a_successful_sign_in_clears_earlier_failures(self):
        for _ in range(4):
            self.login(password="wrong-password")
        self.assertEqual(self.login().status_code, 200)
        for _ in range(5):
            self.assertEqual(self.login(password="wrong-password").status_code, 401)

    def test_client_address_is_trusted_only_with_the_gateway_secret(self):
        spoofed = {"X-Client-Address": "203.0.113.9", "X-Gateway-Secret": "guess"}
        with patch.dict(os.environ, {"GATEWAY_SECRET": GATEWAY}):
            for _ in range(20):
                self.login(email="jin@example.com", **spoofed)
            self.assertEqual(self.login(**spoofed).status_code, 200)
            trusted = {"X-Client-Address": "203.0.113.9", "X-Gateway-Secret": GATEWAY}
            for _ in range(20):
                self.login(email="jin@example.com", **trusted)
            self.assertEqual(self.login(**trusted).status_code, 429)
            self.assertEqual(self.login(**{**trusted, "X-Client-Address": "203.0.113.10"}).status_code, 200)
        long = Request({"type": "http", "headers": [(b"x-gateway-secret", GATEWAY.encode()), (b"x-client-address", b"9" * 500)]})
        with patch.dict(os.environ, {"GATEWAY_SECRET": GATEWAY}):
            self.assertEqual(len(rate_limits.client_address(long)), 64)

    def test_sign_ups_are_limited_per_trusted_address(self):
        trusted = {"X-Client-Address": "203.0.113.9", "X-Gateway-Secret": GATEWAY}
        with patch.dict(os.environ, {"GATEWAY_SECRET": GATEWAY}):
            statuses = [
                self.client.post(
                    "/users",
                    json={"username": f"user{n}", "email": f"user{n}@example.com", "password": "a-long-password"},
                    headers=trusted,
                ).status_code
                for n in range(6)
            ]
        self.assertEqual(statuses, [201] * 5 + [429])

    def test_writes_are_limited_per_account(self):
        tokens = {name: self.login(email=f"{name}@example.com").json()["access_token"] for name in ("maya", "jin")}
        auth = {name: {"Authorization": f"Bearer {token}"} for name, token in tokens.items()}
        allowed, seconds = rate_limits.WRITES_PER_ACCOUNT
        for n in range(allowed):
            response = self.client.post("/posts", json={"title": f"Post {n}", "content": "x"}, headers=auth["maya"])
            self.assertEqual(response.status_code, 201, response.text)
        blocked = self.client.put("/users/jin/follow", headers=auth["maya"])
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(blocked.headers["Retry-After"], str(seconds))
        self.assertEqual(self.client.get("/posts", headers=auth["maya"]).status_code, 200)  # reads stay open
        self.assertEqual(self.client.put("/users/maya/follow", headers=auth["jin"]).status_code, 200)
        self.clock += seconds
        self.assertEqual(self.client.put("/users/jin/follow", headers=auth["maya"]).status_code, 200)
