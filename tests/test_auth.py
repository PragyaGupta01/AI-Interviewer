import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from backend.modules.security.auth import (
    DEMO_EMAIL,
    REMEMBER_SESSION_TTL_SECONDS,
    AuthError,
    AuthStore,
)


class AuthStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database = Path(self.temp_dir.name) / "accounts.sqlite3"
        self.auth = AuthStore(self.database)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_registered_account_and_browser_session_persist_across_store_instances(self):
        identity, token = self.auth.register(
            "Jordan Lee", "JORDAN@example.com", "Long-enough-passphrase-42"
        )

        reopened = AuthStore(self.database)
        resolved = reopened.resolve(token)

        self.assertEqual(resolved, identity)
        with sqlite3.connect(self.database) as connection:
            row = connection.execute(
                "SELECT email, password_hash, password_salt FROM users"
            ).fetchone()
        self.assertEqual(row[0], "jordan@example.com")
        self.assertNotEqual(row[1], "Long-enough-passphrase-42")
        self.assertTrue(row[2])

    def test_login_rejects_wrong_password_and_duplicate_registration(self):
        self.auth.register("Jordan Lee", "jordan@example.com", "Long-enough-passphrase-42")

        with self.assertRaises(AuthError):
            self.auth.login("jordan@example.com", "incorrect-password")
        with self.assertRaises(AuthError):
            self.auth.register("Another Name", "JORDAN@example.com", "Another-long-passphrase")

        identity, token = self.auth.login(
            "jordan@example.com", "Long-enough-passphrase-42"
        )
        self.assertEqual(identity.email, "jordan@example.com")
        self.assertIsNotNone(self.auth.resolve(token))

    def test_demo_session_is_revoked_on_logout(self):
        identity, token = self.auth.create_demo()
        self.assertTrue(identity.is_demo)
        self.assertEqual(identity.email, DEMO_EMAIL)
        self.assertEqual(self.auth.resolve(token), identity)

        self.assertEqual(self.auth.logout(token), identity)
        self.assertIsNone(self.auth.resolve(token))

    def test_fixed_demo_credentials_create_an_isolated_demo_identity(self):
        identity, token = self.auth.login(DEMO_EMAIL, "Demo@123")

        self.assertTrue(identity.is_demo)
        self.assertEqual(identity.email, DEMO_EMAIL)
        self.assertEqual(self.auth.resolve(token), identity)
        with self.assertRaises(AuthError):
            self.auth.login(DEMO_EMAIL, "not-the-demo-password")

    def test_remember_me_uses_the_longer_session_expiry(self):
        self.auth.register("Jordan Lee", "jordan@example.com", "Long-enough-passphrase-42")

        identity, token = self.auth.login(
            "jordan@example.com", "Long-enough-passphrase-42", remember_me=True
        )

        self.assertTrue(identity.remember_me)
        self.assertEqual(identity.session_ttl_seconds, REMEMBER_SESSION_TTL_SECONDS)
        self.assertEqual(self.auth.resolve(token), identity)

    def test_expired_session_is_rejected(self):
        _, token = self.auth.create_demo()
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE auth_sessions SET expires_at = ?",
                (int(time.time()) - 1,),
            )

        self.assertIsNone(self.auth.resolve(token))

    def test_interview_session_cannot_be_used_by_another_identity(self):
        from backend.app import SESSIONS, handle

        sid = "auth-boundary-test-session"
        SESSIONS[sid] = {"auth_id": "first-browser", "ts": time.time()}
        try:
            with self.assertRaises(PermissionError):
                handle("/api/session", {"session": sid}, auth_id="second-browser")
            self.assertTrue(
                handle("/api/delete", {"session": sid}, auth_id="first-browser")["deleted"]
            )
        finally:
            SESSIONS.pop(sid, None)


if __name__ == "__main__":
    unittest.main()
