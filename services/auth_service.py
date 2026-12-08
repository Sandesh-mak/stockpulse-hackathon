import sqlite3
from config import DB_PATH, JWT_SECRET
from repositories import user_repo
from security.auth_security import (
    AuthError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def register_user(username: str, email: str, password: str, db_path: str = DB_PATH) -> dict:
    if not username or len(username.strip()) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if not email or "@" not in email:
        raise ValueError("Please provide a valid email address.")
    pw_hash = hash_password(password)
    try:
        user_id = user_repo.create_user(username, email, pw_hash, db_path=db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError("Username or email is already registered.") from exc
    return {"id": user_id, "username": username.strip(), "email": email.strip().lower()}


def login_user(
    username: str, password: str, db_path: str = DB_PATH, secret: str = JWT_SECRET
) -> dict:
    user = user_repo.get_user_by_username(username, db_path=db_path)
    if not user or not verify_password(password, user["password_hash"]):
        raise AuthError("Invalid username or password.")
    token = create_access_token(user["id"], user["username"], secret=secret)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user["id"], "username": user["username"], "email": user["email"]},
    }


def require_authenticated_user(token: str, secret: str = JWT_SECRET) -> dict:
    payload = decode_access_token(token, secret=secret)
    return {"user_id": int(payload["user_id"]), "username": payload["username"]}
