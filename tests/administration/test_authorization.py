"""Administrator authorization tests."""

import os
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Request

from backend.auth.database import initialize, connect
from backend.auth.sessions import (
    create_session,
    get_session_email,
    revoke_session,
)
from backend.administration.authorization import (
    require_administrator,
)


class AdministratorAuthorizationTests(unittest.TestCase):

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        self.database = Path(temporary.name) / "admin.db"
        initialize(self.database)

        environment = patch.dict(os.environ, {
            "SVD_ADMIN_EMAILS": "admin@example.invalid"
        })
        environment.start()
        self.addCleanup(environment.stop)

        session_lookup = patch(
            "backend.administration.authorization.get_session_email",
            side_effect=lambda token, database_path=None: get_session_email(
                token, self.database
            ),
        )
        session_lookup.start()
        self.addCleanup(session_lookup.stop)

    def request(self, token=None, host=None):
        hostname = host or "supervisedvisitproviders.com"
        headers = [
            (b"host", hostname.encode()),
        ]

        if token:
            headers.append((
                b"cookie",
                f"sv_session={token}".encode(),
            ))

        return Request({
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "https",
            "path": "/api/admin/session",
            "raw_path": b"/api/admin/session",
            "query_string": b"",
            "server": (hostname, 443),
            "client": ("127.0.0.1", 50000),
            "headers": headers,
        })

    def assert_denied(self, request, status):
        with self.assertRaises(HTTPException) as error:
            require_administrator(request)

        self.assertEqual(
            error.exception.status_code,
            status,
        )

    def test_authorized_administrator(self):
        token = create_session(
            "admin@example.invalid",
            self.database,
        )

        self.assertEqual(
            require_administrator(self.request(token)),
            "admin@example.invalid",
        )

    def test_localhost_automatically_authorized(self):
        for host in ("localhost", "127.0.0.1"):
            with self.subTest(host=host):
                self.assertEqual(
                    require_administrator(
                        self.request(host=host)
                    ),
                    "admin@example.invalid",
                )

    def test_production_host_still_requires_login(self):
        self.assert_denied(
            self.request(host="supervisedvisitproviders.com"),
            401,
        )

    def test_unauthenticated_request(self):
        self.assert_denied(self.request(), 401)

    def test_invalid_session(self):
        self.assert_denied(
            self.request("invalid-token"),
            401,
        )

    def test_ordinary_provider(self):
        token = create_session(
            "provider@example.invalid",
            self.database,
        )

        self.assert_denied(self.request(token), 403)

    def test_revoked_session(self):
        token = create_session(
            "admin@example.invalid",
            self.database,
        )

        revoke_session(token, self.database)

        self.assert_denied(self.request(token), 401)

    def test_expired_session(self):
        token = create_session(
            "admin@example.invalid",
            self.database,
        )

        db = connect(self.database)

        try:
            with db:
                db.execute("""
                    UPDATE sessions
                    SET created_at = 1,
                        expires_at = 2
                """)
        finally:
            db.close()

        self.assert_denied(self.request(token), 401)

    def test_removed_administrator(self):
        token = create_session(
            "admin@example.invalid",
            self.database,
        )

        with patch.dict(os.environ, {
            "SVD_ADMIN_EMAILS": ""
        }):
            self.assert_denied(self.request(token), 403)

    def test_missing_allowlist(self):
        token = create_session(
            "admin@example.invalid",
            self.database,
        )

        os.environ.pop("SVD_ADMIN_EMAILS", None)

        self.assert_denied(self.request(token), 403)


if __name__ == "__main__":
    unittest.main()
