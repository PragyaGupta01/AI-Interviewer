"""Persistent account and browser-session storage for the standard-library app."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Generator


SESSION_TTL_SECONDS = 24 * 60 * 60
REMEMBER_SESSION_TTL_SECONDS = 30 * 24 * 60 * 60
PASSWORD_ITERATIONS = 310_000
PASSWORD_MIN_LENGTH = 12
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
COOKIE_NAME = "sai_session"
_DUMMY_SALT = bytes.fromhex("7b2c4fa86e135d90a472bd6340e1fc88")
DEMO_EMAIL = "demo@aiinterviewer.com"
_DEMO_SALT = bytes.fromhex("b3ea7f2c91d604558a21f08bce793461")
_DEMO_PASSWORD_HASH = bytes.fromhex(
    "eac210154b1ea2bfc9f5ffa490d159eac69144360aee81f77219ffcaf7ace3ec"
)


class AuthError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class AuthIdentity:
    session_id: str
    name: str
    email: str | None
    is_demo: bool
    remember_me: bool = False

    @property
    def session_ttl_seconds(self) -> int:
        return REMEMBER_SESSION_TTL_SECONDS if self.remember_me else SESSION_TTL_SECONDS


class AuthStore:
    def __init__(self, database_path: str | Path | None = None):
        self.database_path = Path(database_path) if database_path else (
            Path(__file__).resolve().parents[2] / "data" / "accounts.sqlite3"
        )

    @contextmanager
    def _database(self) -> Generator[sqlite3.Connection, None, None]:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(str(self.database_path), timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    password_salt TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    id TEXT PRIMARY KEY,
                    token_hash TEXT NOT NULL UNIQUE,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    is_demo INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    email TEXT,
                    remember_me INTEGER NOT NULL DEFAULT 0,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS auth_sessions_expiry
                    ON auth_sessions(expires_at);
                """
            )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(auth_sessions)")
            }
            if "remember_me" not in columns:
                connection.execute(
                    "ALTER TABLE auth_sessions ADD COLUMN remember_me INTEGER NOT NULL DEFAULT 0"
                )
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @staticmethod
    def _normalize_email(email: object) -> str:
        value = str(email or "").strip().casefold()
        if len(value) > 254 or not EMAIL_RE.fullmatch(value):
            raise AuthError("Enter a valid email address.")
        return value

    @staticmethod
    def _validate_name(name: object) -> str:
        value = str(name or "").strip()
        if not value or len(value) > 80 or any(ord(char) < 32 for char in value):
            raise AuthError("Enter your name (up to 80 characters).")
        return value

    @staticmethod
    def _validate_password(password: object) -> str:
        value = str(password or "")
        if len(value) < PASSWORD_MIN_LENGTH:
            raise AuthError(f"Use a password with at least {PASSWORD_MIN_LENGTH} characters.")
        if len(value) > 256:
            raise AuthError("Password must be 256 characters or fewer.")
        return value

    @staticmethod
    def _derive_password(password: str, salt: bytes) -> bytes:
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS
        )

    @staticmethod
    def _token_hash(token: str) -> str:
        return hashlib.sha256(token.encode("ascii")).hexdigest()

    @staticmethod
    def _issue_session(
        connection: sqlite3.Connection,
        name: str,
        email: str | None,
        user_id: int | None,
        is_demo: bool,
        remember_me: bool = False,
    ) -> tuple[AuthIdentity, str]:
        token = secrets.token_urlsafe(32)
        session_id = secrets.token_urlsafe(24)
        now = int(time.time())
        connection.execute(
            """
            INSERT INTO auth_sessions
                (id, token_hash, user_id, is_demo, name, email, remember_me, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                AuthStore._token_hash(token),
                user_id,
                int(is_demo),
                name,
                email,
                int(remember_me),
                now,
                now + (REMEMBER_SESSION_TTL_SECONDS if remember_me else SESSION_TTL_SECONDS),
            ),
        )
        return AuthIdentity(session_id, name, email, is_demo, remember_me), token

    def register(self, name: object, email: object, password: object) -> tuple[AuthIdentity, str]:
        clean_name = self._validate_name(name)
        clean_email = self._normalize_email(email)
        clean_password = self._validate_password(password)
        if clean_email == DEMO_EMAIL:
            raise AuthError("That email address is reserved for demo access.", 409)
        salt = secrets.token_bytes(16)
        password_hash = self._derive_password(clean_password, salt).hex()
        now = int(time.time())
        try:
            with self._database() as connection:
                cursor = connection.execute(
                    """
                    INSERT INTO users (name, email, password_hash, password_salt, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (clean_name, clean_email, password_hash, salt.hex(), now),
                )
                return self._issue_session(
                    connection, clean_name, clean_email, int(cursor.lastrowid), False
                )
        except sqlite3.IntegrityError as exc:
            raise AuthError("An account with that email address already exists.", 409) from exc

    def login(
        self, email: object, password: object, remember_me: bool = False
    ) -> tuple[AuthIdentity, str]:
        clean_email = self._normalize_email(email)
        clean_password = str(password or "")
        if not clean_password or len(clean_password) > 256:
            raise AuthError("Invalid email or password.", 401)
        if clean_email == DEMO_EMAIL:
            candidate = self._derive_password(clean_password, _DEMO_SALT)
            if not hmac.compare_digest(candidate, _DEMO_PASSWORD_HASH):
                raise AuthError("Invalid email or password.", 401)
            with self._database() as connection:
                connection.execute(
                    "DELETE FROM auth_sessions WHERE expires_at <= ?", (int(time.time()),)
                )
                return self._issue_session(
                    connection, "Demo Candidate", DEMO_EMAIL, None, True, remember_me
                )
        with self._database() as connection:
            user = connection.execute(
                "SELECT id, name, email, password_hash, password_salt FROM users WHERE email = ?",
                (clean_email,),
            ).fetchone()
            salt = bytes.fromhex(user["password_salt"]) if user else _DUMMY_SALT
            candidate = self._derive_password(clean_password, salt).hex()
            if not user or not hmac.compare_digest(candidate, user["password_hash"]):
                raise AuthError("Invalid email or password.", 401)
            connection.execute(
                "DELETE FROM auth_sessions WHERE expires_at <= ?", (int(time.time()),)
            )
            return self._issue_session(
                connection, user["name"], user["email"], int(user["id"]), False, remember_me
            )

    def create_demo(self) -> tuple[AuthIdentity, str]:
        with self._database() as connection:
            connection.execute(
                "DELETE FROM auth_sessions WHERE expires_at <= ?", (int(time.time()),)
            )
            return self._issue_session(
                connection, "Demo Candidate", DEMO_EMAIL, None, True
            )

    def resolve(self, token: str | None) -> AuthIdentity | None:
        if not token or len(token) > 256 or not token.isascii():
            return None
        now = int(time.time())
        with self._database() as connection:
            row = connection.execute(
                """
                SELECT id, name, email, is_demo, remember_me, expires_at
                FROM auth_sessions WHERE token_hash = ?
                """,
                (self._token_hash(token),),
            ).fetchone()
            if not row:
                return None
            if int(row["expires_at"]) <= now:
                connection.execute("DELETE FROM auth_sessions WHERE id = ?", (row["id"],))
                return None
            connection.execute(
                "UPDATE auth_sessions SET expires_at = ? WHERE id = ?",
                (
                    now + (
                        REMEMBER_SESSION_TTL_SECONDS
                        if row["remember_me"] else SESSION_TTL_SECONDS
                    ),
                    row["id"],
                ),
            )
            return AuthIdentity(
                row["id"], row["name"], row["email"], bool(row["is_demo"]),
                bool(row["remember_me"])
            )

    def logout(self, token: str | None) -> AuthIdentity | None:
        if not token or len(token) > 256 or not token.isascii():
            return None
        with self._database() as connection:
            row = connection.execute(
                "SELECT id, name, email, is_demo, remember_me FROM auth_sessions WHERE token_hash = ?",
                (self._token_hash(token),),
            ).fetchone()
            if not row:
                return None
            connection.execute("DELETE FROM auth_sessions WHERE id = ?", (row["id"],))
            return AuthIdentity(
                row["id"], row["name"], row["email"], bool(row["is_demo"]),
                bool(row["remember_me"])
            )
