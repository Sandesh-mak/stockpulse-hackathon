import sqlite3
from typing import Optional
from config import DB_PATH
from database.db import get_connection, transaction


def create_user(username: str, email: str, password_hash: str, db_path: str = DB_PATH) -> int:
    with transaction(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO users (username, email, password_hash) VALUES (?, ?, ?);",
            (username.strip(), email.strip().lower(), password_hash),
        )
        return int(cur.lastrowid)


def get_user_by_username(username: str, db_path: str = DB_PATH) -> Optional[dict]:
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT id, username, email, password_hash, created_at FROM users WHERE username = ?;",
            (username.strip(),),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_id(user_id: int, db_path: str = DB_PATH) -> Optional[dict]:
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT id, username, email, created_at FROM users WHERE id = ?;",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
