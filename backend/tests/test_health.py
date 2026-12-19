from unittest.mock import Mock

from sqlalchemy.exc import OperationalError

from app.database import database_url, get_db
from app.main import app
from tests.base import ApiTestCase


class HealthTests(ApiTestCase):
    def test_live_does_not_need_database(self):
        def unavailable_db():
            raise AssertionError("Liveness must not connect to the database")
        app.dependency_overrides[get_db] = unavailable_db
        self.assertEqual(self.client.get("/health/live").json(), {"status": "ok"})

    def test_ready_checks_database(self):
        response = self.client.get("/health/ready")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_database_failure_returns_sanitized_503(self):
        session = Mock()
        session.execute.side_effect = OperationalError("SELECT 1", {}, Exception("private database details"))
        app.dependency_overrides[get_db] = lambda: session
        response = self.client.get("/health/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})
        self.assertNotIn("private", response.text)

    def test_explicit_url_takes_precedence(self):
        self.assertEqual(database_url({"DATABASE_URL": "sqlite://", "DB_HOST": "ignored"}), "sqlite://")

    def test_ecs_url_has_no_password_and_preserves_host(self):
        url = database_url({"DB_HOST": "db.example", "DB_USER": "threadnest_app", "DB_NAME": "threadnest"})
        self.assertEqual(url.host, "db.example")
        self.assertEqual(url.username, "threadnest_app")
        self.assertIsNone(url.password)
        self.assertEqual(url.port, 5432)
