"""Accounts and sign-in: usernames, bcrypt passwords, server-side sessions and rate limits."""

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlsplit

import bcrypt
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parents[2]
COOKIE = "taxsaathi_session"
SESSION_SECONDS = 400 * 24 * 3600  # the longest browsers keep a cookie; renewed at every visit, so only logout ends it
BCRYPT_ROUNDS = 12
USERNAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_.]{2,29}")

router = APIRouter(prefix="/api/auth", tags=["auth"])


# ---------- Storage ----------
def database_path() -> Path:
    return Path(os.getenv("TAXSAATHI_AUTH_DB") or BASE_DIR / "data" / "auth" / "users.db")


@contextmanager
def database() -> Iterator[sqlite3.Connection]:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, phone TEXT NOT NULL,
                phone_verified INTEGER NOT NULL DEFAULT 0, password_hash TEXT NOT NULL, created_at REAL NOT NULL);
            CREATE UNIQUE INDEX IF NOT EXISTS verified_phone ON users(phone) WHERE phone_verified = 1;
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS attempts (key TEXT NOT NULL, at REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, title TEXT NOT NULL,
                created_at REAL NOT NULL, updated_at REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS conversations_by_user ON conversations(user_id, updated_at);
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                question TEXT NOT NULL, answer TEXT NOT NULL, status TEXT NOT NULL, sources TEXT NOT NULL,
                topic TEXT NOT NULL, created_at REAL NOT NULL);
            CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id);
            """
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(users)")}
        if "full_name" not in columns:  # accounts made before full names were collected
            connection.execute("ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT ''")
        with connection:
            yield connection
    finally:
        connection.close()


def limit(key: str, allowed: int, window: int, message: str) -> None:
    """Count this attempt and refuse it if there have been too many recently."""
    now = time.time()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM attempts WHERE at < ?", (now - 24 * 3600,))
        used = db.execute("SELECT COUNT(*) FROM attempts WHERE key = ? AND at > ?", (key, now - window)).fetchone()[0]
        if used < allowed:
            db.execute("INSERT INTO attempts VALUES (?, ?)", (key, now))
    if used >= allowed:
        raise HTTPException(status_code=429, detail=message)


def forget_attempts(*keys: str) -> None:
    with database() as db:
        db.executemany("DELETE FROM attempts WHERE key = ?", [(key,) for key in keys])


def client_ip(request: Request) -> str:
    # Behind Render's proxy the visitor's address arrives in a header.
    forwarded = request.headers.get("x-forwarded-for", "") if os.getenv("RENDER") else ""
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")


def fail(message: str, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail=message)


async def block_cross_site_requests(request: Request, call_next):
    """CSRF protection, on top of the SameSite cookie: changes are accepted only from TaxSaathi's own pages."""
    if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if request.headers.get("sec-fetch-site") == "cross-site" or (origin and urlsplit(origin).netloc != request.headers.get("host")):
            return JSONResponse({"detail": "This request did not come from TaxSaathi."}, status_code=403)
    return await call_next(request)


# ---------- Passwords ----------
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode()


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("scrypt$"):  # accounts made earlier; upgraded at their next sign-in
        _, n, r, p, salt, digest = stored.split("$")
        candidate = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p))
        return hmac.compare_digest(candidate, bytes.fromhex(digest))
    secret = password.encode()
    return len(secret) <= 72 and bcrypt.checkpw(secret, stored.encode())


# Checked when a username does not exist, so the reply takes the same time either way.
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


# ---------- Validation ----------
def valid_full_name(name: str) -> str:
    name = " ".join(name.split())
    if not 2 <= len(name) <= 80 or not all(ch.isalpha() or ch in " .'-" or "ऀ" <= ch <= "෿" for ch in name):
        raise fail("Enter your full name using letters only.")
    return name


def valid_mobile(mobile: str) -> str:
    """Optional. Returns the ten digits of an Indian mobile number, or "" when left empty. Not verified."""
    number = re.sub(r"[\s()-]", "", mobile)
    if not number:
        return ""
    match = re.fullmatch(r"(?:\+91|91|0)?([6-9][0-9]{9})", number)
    if not match:
        raise fail("Enter a 10-digit Indian mobile number, or leave it empty.")
    return match[1]


def valid_username(username: str) -> str:
    username = username.strip()
    if not USERNAME_RE.fullmatch(username):
        raise fail("Username must be 3 to 30 characters, start with a letter and use only letters, numbers, dots or underscores.")
    return username


def valid_password(password: str, confirm: str, username: str) -> str:
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise fail("Password must be at least 8 characters and include a letter and a number.")
    if len(password.encode()) > 72:  # bcrypt ignores anything longer
        raise fail("Password is too long. Use at most 72 characters.")
    if password.lower() == username.lower():
        raise fail("Password must not be the same as your username.")
    if password != confirm:
        raise fail("The two passwords do not match.")
    return password


# ---------- Sessions ----------
def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(request: Request, response: Response, user_id: int) -> None:
    token = secrets.token_urlsafe(32)
    with database() as db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?)", (token_hash(token), user_id, time.time() + SESSION_SECONDS))
    send_cookie(request, response, token)


def send_cookie(request: Request, response: Response, token: str) -> None:
    secure = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, samesite="lax", secure=secure, path="/")
    response.headers["Cache-Control"] = "no-store"


def require_user(request: Request) -> dict[str, Any]:
    """Dependency for protected endpoints."""
    token = request.cookies.get(COOKIE)
    if token:
        with database() as db:
            row = db.execute(
                "SELECT users.id, users.username, users.full_name FROM sessions JOIN users ON users.id = sessions.user_id "
                "WHERE token_hash = ? AND expires_at > ?",
                (token_hash(token), time.time()),
            ).fetchone()
        if row:
            return dict(row)
    raise fail("Please log in to continue.", 401)


def create_user(full_name: str, username: str, password: str, mobile: str = "") -> int | None:
    """The new account's id, or None if the username is taken (in any letter case)."""
    password_hash = hash_password(password)
    try:
        with database() as db:
            return db.execute(
                "INSERT INTO users (username, phone, password_hash, created_at, full_name) VALUES (?, ?, ?, ?, ?)",
                (username, mobile, password_hash, time.time(), full_name),
            ).lastrowid
    except sqlite3.IntegrityError:
        return None


# ---------- Request bodies ----------
class RegisterRequest(BaseModel):
    full_name: str = Field(max_length=80)
    username: str = Field(max_length=30)
    password: str = Field(max_length=128)
    confirm_password: str = Field(max_length=128)
    mobile: str = Field(default="", max_length=20)


class LoginRequest(BaseModel):
    username: str = Field(max_length=30)
    password: str = Field(max_length=128)


class ProfileUpdate(BaseModel):
    full_name: str = Field(max_length=80)
    mobile: str | None = Field(default=None, max_length=20)  # None: leave it as it is


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(max_length=128)
    confirm_password: str = Field(max_length=128)


# ---------- Endpoints ----------
@router.get("/me")
def me(request: Request, response: Response) -> dict[str, str]:
    response.headers["Cache-Control"] = "no-store"
    user = require_user(request)
    token = request.cookies[COOKIE]
    with database() as db:  # opening TaxSaathi starts the period again
        db.execute("UPDATE sessions SET expires_at = ? WHERE token_hash = ?", (time.time() + SESSION_SECONDS, token_hash(token)))
    send_cookie(request, response, token)
    return {"username": user["username"], "full_name": user["full_name"]}


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, request: Request, response: Response) -> dict[str, str]:
    """Creates the account and signs the person in."""
    full_name = valid_full_name(payload.full_name)
    username = valid_username(payload.username)
    password = valid_password(payload.password, payload.confirm_password, username)
    mobile = valid_mobile(payload.mobile)
    limit(f"register:{client_ip(request)}", 10, 3600, "Too many sign-up attempts. Please try again later.")
    user_id = create_user(full_name, username, password, mobile)
    if user_id is None:
        raise fail("That username is already taken.", 409)
    start_session(request, response, user_id)
    return {"username": username, "full_name": full_name}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, str]:
    username = payload.username.strip()
    ip = client_ip(request)
    keys = (f"login:{username.lower()}:{ip}", f"login-user:{username.lower()}")
    locked = "Too many wrong attempts. Please wait 15 minutes and try again."
    limit(f"login-ip:{ip}", 30, 900, locked)
    limit(keys[0], 5, 900, locked)
    limit(keys[1], 30, 900, locked)

    with database() as db:
        row = db.execute("SELECT id, username, full_name, password_hash FROM users WHERE username = ?", (username,)).fetchone()
    correct = verify_password(payload.password, row["password_hash"] if row else DUMMY_HASH)
    if not row or not correct:
        raise fail("Wrong username or password.", 401)
    forget_attempts(*keys)
    if row["password_hash"].startswith("scrypt$") and len(payload.password.encode()) <= 72:
        with database() as db:
            db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(payload.password), row["id"]))
    start_session(request, response, row["id"])
    return {"username": row["username"], "full_name": row["full_name"]}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, str]:
    token = request.cookies.get(COOKIE)
    if token:
        with database() as db:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash(token),))
    response.delete_cookie(COOKIE, path="/")
    return {"message": "You have logged out."}


@router.get("/profile")
def profile(request: Request, response: Response) -> dict[str, str]:
    """The signed-in person's own details. Only their own: the account comes from the session cookie."""
    response.headers["Cache-Control"] = "no-store"
    user = require_user(request)
    with database() as db:
        mobile = db.execute("SELECT phone FROM users WHERE id = ?", (user["id"],)).fetchone()["phone"]
    return {"username": user["username"], "full_name": user["full_name"], "mobile": mobile}


@router.patch("/profile")
def update_profile(payload: ProfileUpdate, request: Request) -> dict[str, str]:
    """The full name and mobile number can be changed; the username is fixed."""
    user = require_user(request)
    full_name = valid_full_name(payload.full_name)
    mobile = None if payload.mobile is None else valid_mobile(payload.mobile)
    with database() as db:
        db.execute("UPDATE users SET full_name = ? WHERE id = ?", (full_name, user["id"]))
        if mobile is not None:
            db.execute("UPDATE users SET phone = ?, phone_verified = 0 WHERE id = ?", (mobile, user["id"]))
        mobile = db.execute("SELECT phone FROM users WHERE id = ?", (user["id"],)).fetchone()["phone"]
    return {"username": user["username"], "full_name": full_name, "mobile": mobile}


@router.post("/password/change")
def change_password(payload: PasswordChange, request: Request, response: Response) -> dict[str, str]:
    """Needs the current password. Every other signed-in device is signed out."""
    user = require_user(request)
    key = f"password-change:{user['id']}"
    limit(key, 5, 900, "Too many wrong attempts. Please wait 15 minutes and try again.")
    with database() as db:
        stored = db.execute("SELECT password_hash FROM users WHERE id = ?", (user["id"],)).fetchone()["password_hash"]
    if not verify_password(payload.current_password, stored):
        raise fail("Your current password is not correct.")
    forget_attempts(key)
    password = valid_password(payload.new_password, payload.confirm_password, user["username"])
    if password == payload.current_password:
        raise fail("Choose a password that is different from the current one.")
    with database() as db:
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), user["id"]))
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user["id"],))
    start_session(request, response, user["id"])
    return {"message": "Your password has been changed."}
