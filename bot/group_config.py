import os
import sqlite3
import threading

from dotenv import load_dotenv

load_dotenv(override=True)

DB_PATH = os.getenv("DB_PATH", "./data/groups.db")
_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH, check_same_thread=False)


def init_db() -> None:
    with _lock:
        con = _connect()
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS group_configs (
                group_id           INTEGER PRIMARY KEY,
                consultant_username TEXT    NOT NULL
            )
            """
        )
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_users (
                username TEXT PRIMARY KEY
            )
            """
        )
        # Usuarios ignorados por defecto (consultores/staff que están en todos los grupos)
        _INITIAL_STAFF = ["jorgegiraldo_estratega"]
        for u in _INITIAL_STAFF:
            con.execute(
                "INSERT OR IGNORE INTO staff_users (username) VALUES (?)", (u,)
            )
        con.commit()
        con.close()


def get_consultant(group_id: int) -> str | None:
    with _lock:
        con = _connect()
        row = con.execute(
            "SELECT consultant_username FROM group_configs WHERE group_id = ?",
            (group_id,),
        ).fetchone()
        con.close()
        return row[0] if row else None


def set_consultant(group_id: int, username: str) -> None:
    with _lock:
        con = _connect()
        con.execute(
            "INSERT OR REPLACE INTO group_configs (group_id, consultant_username) VALUES (?, ?)",
            (group_id, username.lstrip("@")),
        )
        con.commit()
        con.close()


def add_staff_user(username: str) -> None:
    """Agrega un usuario a la lista de ignorados (acepta con o sin @)."""
    with _lock:
        con = _connect()
        con.execute(
            "INSERT OR IGNORE INTO staff_users (username) VALUES (?)",
            (username.lstrip("@").lower(),),
        )
        con.commit()
        con.close()


def is_staff_user(username: str) -> bool:
    """Devuelve True si el usuario está en la lista de ignorados."""
    with _lock:
        con = _connect()
        row = con.execute(
            "SELECT 1 FROM staff_users WHERE username = ?",
            (username.lstrip("@").lower(),),
        ).fetchone()
        con.close()
        return row is not None


def list_staff_users() -> list[str]:
    """Devuelve todos los usernames ignorados."""
    with _lock:
        con = _connect()
        rows = con.execute(
            "SELECT username FROM staff_users ORDER BY username"
        ).fetchall()
        con.close()
        return [r[0] for r in rows]


def list_groups() -> list[dict]:
    with _lock:
        con = _connect()
        rows = con.execute(
            "SELECT group_id, consultant_username FROM group_configs ORDER BY group_id"
        ).fetchall()
        con.close()
        return [{"group_id": r[0], "consultant_username": r[1]} for r in rows]
