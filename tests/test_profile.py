"""Profile page endpoints: own details, name change, password change."""
from fastapi.testclient import TestClient

from src.api import auth
from src.api.main import app

OLD, NEW = "first-pass-1", "second-pass-2"


def signed_in(username):
    client = TestClient(app)
    body = {"full_name": "Asha Rao", "username": username, "password": OLD, "confirm_password": OLD}
    assert client.post("/api/auth/register", json=body).status_code == 201
    return client


def change(client, current=OLD, new=NEW, confirm=None):
    return client.post("/api/auth/password/change",
                       json={"current_password": current, "new_password": new, "confirm_password": confirm or new})


def test_profile_needs_a_session():
    client = TestClient(app)
    assert client.get("/api/auth/profile").status_code == 401
    assert client.patch("/api/auth/profile", json={"full_name": "Someone Else"}).status_code == 401
    assert change(client).status_code == 401


def test_name_is_saved_and_nothing_else_can_change():
    client = signed_in("prof_name")
    reply = client.patch("/api/auth/profile", json={"full_name": "  Asha   Kumari ", "username": "hacker"})
    assert reply.json() == {"username": "prof_name", "full_name": "Asha Kumari", "mobile": ""}
    assert client.get("/api/auth/profile").json() == {"username": "prof_name", "full_name": "Asha Kumari", "mobile": ""}
    assert client.patch("/api/auth/profile", json={"full_name": "4"}).status_code == 400


def test_cross_site_change_is_refused():
    client = signed_in("prof_site")
    reply = client.patch("/api/auth/profile", json={"full_name": "Evil Name"}, headers={"origin": "https://example.com"})
    assert reply.status_code == 403


def test_password_change_checks_input():
    client = signed_in("prof_checks")
    assert change(client, current="wrong-pass-1").status_code == 400
    assert change(client, new="short1").status_code == 400
    assert change(client, confirm="different-pass-3").status_code == 400
    assert change(client, new=OLD).status_code == 400


def test_password_change_replaces_the_password_and_signs_out_other_devices():
    client = signed_in("profileuser")
    other = TestClient(app)
    assert other.post("/api/auth/login", json={"username": "profileuser", "password": OLD}).status_code == 200
    assert change(client).status_code == 200
    assert client.get("/api/auth/me").status_code == 200
    assert other.get("/api/auth/me").status_code == 401
    assert other.post("/api/auth/login", json={"username": "profileuser", "password": OLD}).status_code == 401
    assert other.post("/api/auth/login", json={"username": "profileuser", "password": NEW}).status_code == 200
    with auth.database() as db:
        stored = db.execute("SELECT password_hash FROM users WHERE username = 'profileuser'").fetchone()[0]
    assert NEW not in stored and stored.startswith("$2")


def test_mobile_number_is_optional_and_editable():
    client = TestClient(app)
    body = {"full_name": "Asha Rao", "username": "mobile_user", "password": "preview-only-1", "confirm_password": "preview-only-1"}
    assert client.post("/api/auth/register", json={**body, "mobile": "12345"}).status_code == 400
    assert client.post("/api/auth/register", json={**body, "mobile": "+91 98765-43210"}).status_code == 201
    assert client.get("/api/auth/profile").json()["mobile"] == "9876543210"
    changed = client.patch("/api/auth/profile", json={"full_name": "Asha Rao", "mobile": "9123456780"})
    assert changed.json()["mobile"] == "9123456780"
    assert client.patch("/api/auth/profile", json={"full_name": "Asha K"}).json()["mobile"] == "9123456780"  # not sent: unchanged
    assert client.patch("/api/auth/profile", json={"full_name": "Asha K", "mobile": "abc"}).status_code == 400
    assert client.patch("/api/auth/profile", json={"full_name": "Asha K", "mobile": ""}).json()["mobile"] == ""
