"""Search history: saving, reopening, searching, renaming, deleting and keeping people apart. No model calls."""

import sqlite3
import os
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from src.api import auth, history, main

SOURCE = {"number": 1, "budget_year": "2025-26", "reference": "Paragraph 159", "pdf_page_number": 28,
          "source_filename": "bs2025_26.pdf", "excerpt": "No income tax payable."}


@pytest.fixture(autouse=True)
def real_sign_in(monkeypatch, tmp_path):
    monkeypatch.setenv("TAXSAATHI_AUTH_DB", str(tmp_path / "users.db"))
    saved = main.app.dependency_overrides.pop(auth.require_user, None)
    yield
    if saved:
        main.app.dependency_overrides[auth.require_user] = saved


def person(username):
    """A client signed in as a new account."""
    with auth.database() as db:
        db.execute(
            "INSERT INTO users (username, phone, password_hash, created_at, full_name) VALUES (?, ?, ?, ?, ?)",
            (username, "+919000000000", auth.hash_password("test-pass-123"), time.time(), username),
        )
    client = TestClient(main.app)
    assert client.post("/api/auth/login", json={"username": username, "password": "test-pass-123"}).status_code == 200
    return client


def ask(client, query, conversation_id=None, status="ok"):
    result = {"status": status, "answer": f"About {query} [1]", "sources": [SOURCE], "topic": query}
    with patch.object(main, "run_guarded_pipeline", return_value=dict(result)):
        response = client.post("/api/chat", json={"query": query, "conversation_id": conversation_id})
    assert response.status_code == 200
    return response.json()


def titles(client, q=""):
    return [c["title"] for c in client.get("/api/conversations", params={"q": q}).json()["conversations"]]


def test_a_conversation_is_saved_reopened_and_continued():
    asha = person("asha")
    first = ask(asha, "What is a rebate?")["conversation_id"]
    assert ask(asha, "Give me an example", first)["conversation_id"] == first

    saved = asha.get(f"/api/conversations/{first}").json()
    assert saved["title"] == "What is a rebate?"
    assert [m["question"] for m in saved["messages"]] == ["What is a rebate?", "Give me an example"]
    assert saved["messages"][0]["sources"] == [SOURCE] and saved["messages"][0]["answer"].startswith("About")
    assert saved["messages"][1]["topic"] == "Give me an example"


def test_newest_first_search_and_history_survives_a_new_login():
    asha = person("asha")
    rebate = ask(asha, "What is a rebate?")["conversation_id"]
    ask(asha, "What is TDS?")
    assert titles(asha) == ["What is TDS?", "What is a rebate?"]
    ask(asha, "and the standard deduction 100%_?", rebate)  # continuing moves it to the top
    assert titles(asha) == ["What is a rebate?", "What is TDS?"]
    assert titles(asha, "tds") == ["What is TDS?"]
    assert titles(asha, "standard deduction") == ["What is a rebate?"]  # found by a later question
    assert titles(asha, "%_") == ["What is a rebate?"]  # taken literally, not as wildcards

    again = TestClient(main.app)
    again.post("/api/auth/login", json={"username": "asha", "password": "test-pass-123"})
    assert len(titles(again)) == 2


def test_rename_delete_and_clear():
    asha = person("asha")
    one = ask(asha, "first")["conversation_id"]
    ask(asha, "second")
    assert asha.patch(f"/api/conversations/{one}", json={"title": "  My rebate notes  "}).json()["title"] == "My rebate notes"
    assert asha.patch(f"/api/conversations/{one}", json={"title": "   "}).status_code == 400
    assert asha.delete(f"/api/conversations/{one}").status_code == 200
    assert titles(asha) == ["second"] and asha.get(f"/api/conversations/{one}").status_code == 404
    assert asha.delete("/api/conversations").json() == {"deleted": 1}
    assert titles(asha) == []
    db = sqlite3.connect(os.environ["TAXSAATHI_AUTH_DB"])
    assert db.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0
    db.close()


def test_one_person_can_never_reach_anothers_conversations():
    asha, ravi = person("asha"), person("ravi")
    private = ask(asha, "asha private question")["conversation_id"]

    assert titles(ravi) == [] and titles(ravi, "private") == []
    assert ravi.get(f"/api/conversations/{private}").status_code == 404
    assert ravi.patch(f"/api/conversations/{private}", json={"title": "mine now"}).status_code == 404
    assert ravi.delete(f"/api/conversations/{private}").status_code == 404
    assert ravi.delete("/api/conversations").json() == {"deleted": 0}

    # Sending someone else's id with a question starts a new conversation of one's own.
    assert ask(ravi, "ravi question", private)["conversation_id"] != private
    saved = asha.get(f"/api/conversations/{private}").json()
    assert saved["title"] == "asha private question" and len(saved["messages"]) == 1


def test_history_needs_sign_in():
    client = TestClient(main.app)
    assert client.get("/api/conversations").status_code == 401
    assert client.delete("/api/conversations").status_code == 401
    assert client.get("/api/conversations/anything").status_code == 401


@pytest.mark.parametrize("status", sorted(history.NOT_SAVED))
def test_failures_and_distress_messages_are_not_written_down(status):
    asha = person("asha")
    assert "conversation_id" not in ask(asha, "message", status=status)
    assert titles(asha) == []


def test_long_titles_are_shortened():
    assert len(history.make_title("word " * 50)) <= 80
