import sqlite3
from config import DB_PATH, JWT_SECRET
from repositories import catalog_repo
from services.auth_service import require_authenticated_user


def add_category(
    token: str, name: str, description: str = "", db_path: str = DB_PATH, secret: str = JWT_SECRET
) -> int:
    user = require_authenticated_user(token, secret=secret)
    if not name or not name.strip():
        raise ValueError("Category name cannot be empty.")
    try:
        return catalog_repo.create_category(user["user_id"], name, description, db_path=db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"Category '{name.strip()}' already exists.") from exc


def get_categories(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> list[dict]:
    user = require_authenticated_user(token, secret=secret)
    return catalog_repo.list_categories(user["user_id"], db_path=db_path)


def add_supplier(
    token: str, name: str, contact_info: str = "", db_path: str = DB_PATH, secret: str = JWT_SECRET
) -> int:
    user = require_authenticated_user(token, secret=secret)
    if not name or not name.strip():
        raise ValueError("Supplier name cannot be empty.")
    try:
        return catalog_repo.create_supplier(user["user_id"], name, contact_info, db_path=db_path)
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"Supplier '{name.strip()}' already exists.") from exc


def get_suppliers(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> list[dict]:
    user = require_authenticated_user(token, secret=secret)
    return catalog_repo.list_suppliers(user["user_id"], db_path=db_path)


def add_product(
    token: str,
    category_id: int,
    supplier_id: int,
    sku: str,
    name: str,
    unit_price: float,
    opening_stock: int,
    min_stock_threshold: int,
    lead_time_days: int = 3,
    db_path: str = DB_PATH,
    secret: str = JWT_SECRET,
) -> int:
    user = require_authenticated_user(token, secret=secret)
    if not sku or not sku.strip():
        raise ValueError("Product SKU is required.")
    if not name or not name.strip():
        raise ValueError("Product name is required.")
    if unit_price < 0:
        raise ValueError("Unit price cannot be negative.")
    if opening_stock < 0 or min_stock_threshold < 0:
        raise ValueError("Stock quantities cannot be negative.")
    if lead_time_days < 1:
        raise ValueError("Lead time must be at least 1 day.")
    try:
        return catalog_repo.create_product(
            user["user_id"],
            category_id,
            supplier_id,
            sku,
            name,
            unit_price,
            opening_stock,
            min_stock_threshold,
            lead_time_days,
            db_path=db_path,
        )
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"Product SKU '{sku.strip().upper()}' already exists.") from exc


def get_products(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> list[dict]:
    user = require_authenticated_user(token, secret=secret)
    return catalog_repo.list_products(user["user_id"], db_path=db_path)


def edit_product(
    token: str,
    product_id: int,
    name: str,
    unit_price: float,
    min_stock_threshold: int,
    lead_time_days: int,
    db_path: str = DB_PATH,
    secret: str = JWT_SECRET,
) -> bool:
    user = require_authenticated_user(token, secret=secret)
    if not name or not name.strip():
        raise ValueError("Product name cannot be empty.")
    if unit_price < 0 or min_stock_threshold < 0 or lead_time_days < 1:
        raise ValueError("Invalid numeric values for price, threshold, or lead time.")
    updated = catalog_repo.update_product(
        user["user_id"], product_id, name, unit_price, min_stock_threshold, lead_time_days, db_path=db_path
    )
    if not updated:
        raise ValueError("Product not found or unauthorized.")
    return True


def remove_product(
    token: str, product_id: int, db_path: str = DB_PATH, secret: str = JWT_SECRET
) -> bool:
    user = require_authenticated_user(token, secret=secret)
    deleted = catalog_repo.delete_product(user["user_id"], product_id, db_path=db_path)
    if not deleted:
        raise ValueError("Product not found or unauthorized.")
    return True
