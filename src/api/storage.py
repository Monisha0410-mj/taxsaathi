"""Where accounts, sessions and search history are kept.

With DATABASE_URL set (a Postgres address, such as the free one from Neon) everything is stored there and survives
restarts and redeploys. Without it a SQLite file is used, which is fine on a computer but is erased on Render's free plan.
"""

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

try:
    import psycopg
    from psycopg_pool import ConnectionPool
except ImportError:  # only needed when DATABASE_URL is set
    psycopg = None
    ConnectionPool = None

BASE_DIR = Path(__file__).resolve().parents[2]

IntegrityError: tuple[type[BaseException], ...] = (sqlite3.IntegrityError,)
DatabaseError: tuple[type[BaseException], ...] = (sqlite3.Error,)
if psycopg:
    IntegrityError += (psycopg.errors.IntegrityError,)
    DatabaseError += (psycopg.Error,)


def database_url() -> str:
    return os.getenv("DATABASE_URL", "").strip()


def is_postgres() -> bool:
    return bool(database_url())


def database_path() -> Path:
    return Path(os.getenv("TAXSAATHI_AUTH_DB") or BASE_DIR / "data" / "auth" / "users.db")


SQLITE_SCHEMA = """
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

POSTGRES_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS users (
        id BIGSERIAL PRIMARY KEY, username TEXT NOT NULL, phone TEXT NOT NULL DEFAULT '',
        phone_verified INTEGER NOT NULL DEFAULT 0, password_hash TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL,
        full_name TEXT NOT NULL DEFAULT '')""",
    "CREATE UNIQUE INDEX IF NOT EXISTS users_username_any_case ON users (lower(username))",
    "CREATE UNIQUE INDEX IF NOT EXISTS verified_phone ON users(phone) WHERE phone_verified = 1",
    """CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        expires_at DOUBLE PRECISION NOT NULL)""",
    'CREATE TABLE IF NOT EXISTS attempts ("key" TEXT NOT NULL, "at" DOUBLE PRECISION NOT NULL)',
    'CREATE INDEX IF NOT EXISTS attempts_by_key ON attempts("key", "at")',
    """CREATE TABLE IF NOT EXISTS conversations (
        id TEXT PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE, title TEXT NOT NULL,
        created_at DOUBLE PRECISION NOT NULL, updated_at DOUBLE PRECISION NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS conversations_by_user ON conversations(user_id, updated_at)",
    """CREATE TABLE IF NOT EXISTS messages (
        id BIGSERIAL PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        question TEXT NOT NULL, answer TEXT NOT NULL, status TEXT NOT NULL, sources TEXT NOT NULL,
        topic TEXT NOT NULL, created_at DOUBLE PRECISION NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages(conversation_id, id)",
]


# ---------- SQLite ----------
@contextmanager
def _sqlite() -> Iterator[sqlite3.Connection]:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SQLITE_SCHEMA)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(users)")}
        if "full_name" not in columns:  # accounts made before full names were collected
            connection.execute("ALTER TABLE users ADD COLUMN full_name TEXT NOT NULL DEFAULT ''")
        with connection:
            yield connection
    finally:
        connection.close()


# ---------- Postgres ----------
class Row(dict):
    """A result row that can be read by column name or by position, like SQLite's."""

    def __getitem__(self, key: Any) -> Any:
        return list(self.values())[key] if isinstance(key, int) else super().__getitem__(key)


def _row_factory(cursor: Any):
    names = [column.name for column in cursor.description or []]
    return lambda values: Row(zip(names, values))


class _Postgres:
    """Lets the rest of the code write ``db.execute("... ?", params)`` for either database."""

    def __init__(self, connection: Any) -> None:
        self.connection = connection

    def execute(self, sql: str, params: Any = ()) -> Any:
        return self.connection.execute(sql.replace("?", "%s"), params)

    def executemany(self, sql: str, rows: Any) -> None:
        with self.connection.cursor() as cursor:
            cursor.executemany(sql.replace("?", "%s"), rows)


_pool: Any = None
_pool_lock = threading.Lock()
_ready: set[str] = set()


def _get_pool() -> Any:
    global _pool
    if psycopg is None:
        raise RuntimeError("DATABASE_URL is set but psycopg is not installed.")
    with _pool_lock:
        if _pool is None or _pool.closed or _pool.conninfo != database_url():
            _pool = ConnectionPool(
                database_url(), min_size=1, max_size=int(os.getenv("DATABASE_POOL_SIZE", "5")), open=False, timeout=20,
                kwargs={"row_factory": _row_factory}, check=ConnectionPool.check_connection,  # drops connections the host closed
            )
            _pool.open(wait=True, timeout=30)
        return _pool


@contextmanager
def _postgres() -> Iterator[_Postgres]:
    pool = _get_pool()
    with pool.connection() as connection:  # commits when the block ends, rolls back if it raises
        if database_url() not in _ready:
            for statement in POSTGRES_SCHEMA:
                connection.execute(statement)
            _ready.add(database_url())
        yield _Postgres(connection)


@contextmanager
def database() -> Iterator[Any]:
    with (_postgres() if is_postgres() else _sqlite()) as db:
        yield db
