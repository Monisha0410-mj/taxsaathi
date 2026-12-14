"""Registration, sign-in, sessions and limits."""

import hashlib
import os
import sqlite3

import pytest
from fastapi.testclient import TestClient

from src.api import auth
from src.api.main import app

PASSWORD = "test-pass-123"


@pytest.fixture(autouse=True)
def real_sign_in(monkeypatch, tmp_path):
    monkeypatch.setenv("TAXSAATHI_AUTH_DB", str(tmp_path / "users.db"))
    saved = app.dependency_overrides.pop(auth.require_user, None)
    yield
    if saved:
        app.dependency_overrides[auth.require_user] = saved


def details(username="asha_k", **extra):
    return {"full_name": "Asha Kumar", "username": username, "password": PASSWORD, "confirm_password": PASSWORD, **extra}


def rows(sql):
    db = sqlite3.connect(os.environ["TAXSAATHI_AUTH_DB"])
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def test_protected_endpoints_need_sign_in():
    client = TestClient(app)
    assert client.post("/api/chat", json={"query": "What is a rebate?"}).status_code == 401
    assert client.get("/api/announcements").status_code == 401
    assert client.get("/api/pdfs/bs2025_26.pdf").status_code == 401
    assert client.get("/").status_code == 200 and client.get("/health").status_code == 200


def test_registering_creates_the_account_and_signs_in():
    client = TestClient(app)
    created = client.post("/api/auth/register", json=details())
    assert created.status_code == 201 and created.json() == {"username": "asha_k", "full_name": "Asha Kumar"}
    stored = rows("SELECT password_hash FROM users")[0][0]
    assert stored.startswith("$2b$") and PASSWORD not in stored
    cookie = created.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    assert client.get("/api/announcements").status_code == 200


def test_usernames_are_unique_in_any_letter_case():
    client = TestClient(app)
    assert client.post("/api/auth/register", json=details()).status_code == 201
    again = client.post("/api/auth/register", json=details(username="ASHA_K"))
    assert again.status_code == 409 and "username" in again.json()["detail"]
    assert client.post("/api/auth/register", json=details(username="ravi")).status_code == 201  # a second person


@pytest.mark.parametrize("bad", [
    {"full_name": "1"}, {"username": "a b"}, {"password": "short1", "confirm_password": "short1"},
    {"password": "onlyletters", "confirm_password": "onlyletters"}, {"confirm_password": "other-pass-1"},
])
def test_bad_input_is_refused(bad):
    assert TestClient(app).post("/api/auth/register", json={**details(), **bad}).status_code == 400


def test_sign_ups_are_limited():
    client = TestClient(app)
    answers = [client.post("/api/auth/register", json=details(username=f"person{i}")).status_code for i in range(11)]
    assert answers == [201] * 10 + [429]


def test_sms_verification_is_gone():
    client = TestClient(app)
    for path in ("/api/auth/otp/verify", "/api/auth/otp/resend", "/api/auth/password/forgot", "/api/auth/password/reset"):
        assert client.post(path, json={}).status_code == 404
    assert client.get("/api/auth/config").status_code == 404


def test_login_logout_and_wrong_password_limit():
    client = TestClient(app)
    client.post("/api/auth/register", json=details())
    token = client.cookies.get(auth.COOKIE)
    assert client.post("/api/auth/logout").status_code == 200
    client.cookies.set(auth.COOKIE, token)  # an old cookie must be useless after logout
    assert client.get("/api/auth/me").status_code == 401

    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": "ASHA_K", "password": PASSWORD}).status_code == 200
    assert client.get("/api/auth/me").json()["username"] == "asha_k"

    wrong = {"username": "asha_k", "password": "wrong-pass-1"}
    assert [client.post("/api/auth/login", json=wrong).status_code for _ in range(6)] == [401] * 5 + [429]


def test_earlier_accounts_still_work_and_are_upgraded():
    salt = b"0123456789abcdef"
    old = f"scrypt$16384$8$5${salt.hex()}${hashlib.scrypt(PASSWORD.encode(), salt=salt, n=16384, r=8, p=5).hex()}"
    db = sqlite3.connect(os.environ["TAXSAATHI_AUTH_DB"])
    with db:
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE, phone TEXT NOT NULL,"
                   " phone_verified INTEGER NOT NULL DEFAULT 0, password_hash TEXT NOT NULL, created_at REAL NOT NULL)")
        db.execute("INSERT INTO users VALUES (1, 'old_user', '+919000000009', 0, ?, 0)", (old,))
    db.close()
    client = TestClient(app)
    assert client.post("/api/auth/login", json={"username": "old_user", "password": PASSWORD}).status_code == 200
    assert rows("SELECT password_hash FROM users")[0][0].startswith("$2b$")


def test_cross_site_requests_are_refused():
    client = TestClient(app)
    foreign = client.post("/api/auth/register", json=details(), headers={"Origin": "https://evil.example"})
    flagged = client.post("/api/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})
    own = client.post("/api/auth/register", json=details(), headers={"Origin": "http://testserver"})
    assert foreign.status_code == 403 and flagged.status_code == 403 and own.status_code == 201
