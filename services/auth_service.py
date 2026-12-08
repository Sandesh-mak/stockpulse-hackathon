from __future__ import annotations

import sqlite3

from config import DB_PATH, JWT_SECRET
from database.db import transaction
from repositories import user_repo
from security.auth_security import (
    AuthError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def register_user(username: str, email: str, password: str, db_path: str = DB_PATH) -> dict:
    clean_username = username.strip()
    clean_email = email.strip().lower()

    if len(clean_username) < 3:
        raise ValueError("Username must be at least 3 characters long.")
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise ValueError("Please provide a valid email address.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")

    if user_repo.get_user_by_username(clean_username, db_path=db_path):
        raise ValueError("Username is already taken.")

    pw_hash = hash_password(password)
    try:
        user_id = user_repo.create_user(clean_username, clean_email, pw_hash, db_path=db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError("Username or email is already registered.") from exc
    return {"id": user_id, "username": clean_username, "email": clean_email}


def login_user(
    username_or_email: str,
    password: str,
    db_path: str = DB_PATH,
    secret: str = JWT_SECRET,
) -> dict:
    identifier = username_or_email.strip()
    if not identifier or not password:
        raise AuthError("Username/email and password are required.")

    user = user_repo.get_user_by_username(identifier, db_path=db_path)
    if not user and hasattr(user_repo, "get_user_by_email"):
        user = user_repo.get_user_by_email(identifier.lower(), db_path=db_path)

    if not user or not verify_password(password, user["password_hash"]):
        raise AuthError("Invalid username/email or password.")

    token = create_access_token(
        user_id=int(user["id"]),
        username=str(user["username"]),
        secret=secret,
    )
    return {
        "access_token": token,
        "user": {
            "id": int(user["id"]),
            "username": str(user["username"]),
            "email": str(user["email"]),
        },
    }


def require_authenticated_user(token: str | None, secret: str = JWT_SECRET) -> dict:
    if not token:
        raise AuthError("Authentication required. Please log in.")
    claims = decode_access_token(token, secret=secret)
    if "user_id" not in claims:
        raise AuthError("Token missing user_id claim.")
    return claims


def reset_user_inventory_data(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> None:
    claims = require_authenticated_user(token, secret=secret)
    user_id = int(claims["user_id"])
    with transaction(db_path) as conn:
        conn.execute("DELETE FROM stock_movements WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM sales WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM purchases WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM products WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM categories WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM suppliers WHERE user_id = ?", (user_id,))


def delete_user_account(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> None:
    claims = require_authenticated_user(token, secret=secret)
    user_id = int(claims["user_id"])
    with transaction(db_path) as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))