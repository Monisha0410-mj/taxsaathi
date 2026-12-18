"""Search history: each signed-in person's conversations, kept in the account database.

Every query here is filtered by the signed-in user's id, so one person can never reach another's.
A conversation that is not yours answers exactly like one that does not exist.
"""

import json
import secrets
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from src.api.auth import database, require_user
from src.api.storage import DatabaseError

TITLE_CHARS = 80
LIST_LIMIT = 300
# Failures are not worth keeping. Messages about self-harm are deliberately not written down.
NOT_SAVED = {"api_error", "config_error", "support", "blocked_empty"}


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/conversations", tags=["history"], dependencies=[Depends(no_store)])


def make_title(question: str) -> str:
    text = " ".join(question.split())
    return text if len(text) <= TITLE_CHARS else f"{text[:TITLE_CHARS - 1].rstrip()}…"


def save(user_id: int, conversation_id: str | None, question: str, result: dict[str, Any]) -> str | None:
    """Add one question and answer; returns the conversation's id, or None if nothing was stored."""
    if result.get("status") in NOT_SAVED:
        return None
    now = time.time()
    try:
        with database() as db:
            owned = conversation_id and db.execute(
                "SELECT 1 FROM conversations WHERE id = ? AND user_id = ?", (conversation_id, user_id)
            ).fetchone()
            if not owned:
                conversation_id = secrets.token_urlsafe(12)
                db.execute(
                    "INSERT INTO conversations VALUES (?, ?, ?, ?, ?)", (conversation_id, user_id, make_title(question), now, now)
                )
            db.execute(
                "INSERT INTO messages (conversation_id, question, answer, status, sources, topic, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (conversation_id, question, result.get("answer", ""), result.get("status", ""),
                 json.dumps(result.get("sources", []), default=str), result.get("topic") or "", now),
            )
            db.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conversation_id))
    except DatabaseError as error:
        print(f"History not saved: {type(error).__name__}")  # an answer must still reach the person
        return None
    return conversation_id


def missing() -> HTTPException:
    return HTTPException(status_code=404, detail="Conversation not found.")


class RenameRequest(BaseModel):
    title: str = Field(max_length=200)


@router.get("")
def list_conversations(q: str = Query(default="", max_length=100), user: dict = Depends(require_user)) -> dict[str, Any]:
    """Newest first. ``q`` searches titles and the questions asked."""
    sql = "SELECT id, title, updated_at FROM conversations c WHERE user_id = ?"
    params: list[Any] = [user["id"]]
    if q.strip():
        pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        sql += (" AND (lower(title) LIKE lower(?) ESCAPE '\\' OR EXISTS (SELECT 1 FROM messages m "
                "WHERE m.conversation_id = c.id AND lower(m.question) LIKE lower(?) ESCAPE '\\'))")
        params += [pattern, pattern]
    with database() as db:
        rows = db.execute(f"{sql} ORDER BY updated_at DESC LIMIT {LIST_LIMIT}", params).fetchall()
    return {"conversations": [dict(row) for row in rows]}


@router.get("/{conversation_id}")
def open_conversation(conversation_id: str, user: dict = Depends(require_user)) -> dict[str, Any]:
    with database() as db:
        conversation = db.execute(
            "SELECT id, title, updated_at FROM conversations WHERE id = ? AND user_id = ?", (conversation_id, user["id"])
        ).fetchone()
        if not conversation:
            raise missing()
        rows = db.execute(
            "SELECT question, answer, status, sources, topic, created_at FROM messages WHERE conversation_id = ? ORDER BY id",
            (conversation_id,),
        ).fetchall()
    return {**dict(conversation), "messages": [{**dict(row), "sources": json.loads(row["sources"])} for row in rows]}


@router.patch("/{conversation_id}")
def rename_conversation(conversation_id: str, payload: RenameRequest, user: dict = Depends(require_user)) -> dict[str, str]:
    title = make_title(payload.title)
    if not title:
        raise HTTPException(status_code=400, detail="Enter a name for this conversation.")
    with database() as db:
        changed = db.execute(
            "UPDATE conversations SET title = ? WHERE id = ? AND user_id = ?", (title, conversation_id, user["id"])
        ).rowcount
    if not changed:
        raise missing()
    return {"id": conversation_id, "title": title}


@router.delete("/{conversation_id}")
def delete_conversation(conversation_id: str, user: dict = Depends(require_user)) -> dict[str, int]:
    with database() as db:
        deleted = db.execute("DELETE FROM conversations WHERE id = ? AND user_id = ?", (conversation_id, user["id"])).rowcount
    if not deleted:
        raise missing()
    return {"deleted": deleted}


@router.delete("")
def clear_history(user: dict = Depends(require_user)) -> dict[str, int]:
    with database() as db:
        deleted = db.execute("DELETE FROM conversations WHERE user_id = ?", (user["id"],)).rowcount
    return {"deleted": deleted}
