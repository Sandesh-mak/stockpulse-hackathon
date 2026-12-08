from datetime import date
from config import DB_PATH, JWT_SECRET
from repositories import transaction_repo
from services.auth_service import require_authenticated_user


def process_purchase(
    token: str,
    product_id: int,
    supplier_id: int,
    quantity: int,
    unit_cost: float,
    purchase_date: str | None = None,
    reference_no: str = "",
    db_path: str = DB_PATH,
    secret: str = JWT_SECRET,
) -> dict:
    user = require_authenticated_user(token, secret=secret)
    if quantity <= 0:
        raise ValueError("Purchase quantity must be greater than zero.")
    if unit_cost < 0:
        raise ValueError("Unit cost cannot be negative.")
    p_date = purchase_date or date.today().isoformat()
    return transaction_repo.record_purchase_atomic(
        user["user_id"],
        product_id,
        supplier_id,
        quantity,
        unit_cost,
        p_date,
        reference_no,
        db_path=db_path,
    )


def process_sale(
    token: str,
    product_id: int,
    quantity: int,
    sale_date: str | None = None,
    reference_no: str = "",
    db_path: str = DB_PATH,
    secret: str = JWT_SECRET,
) -> dict:
    user = require_authenticated_user(token, secret=secret)
    if quantity <= 0:
        raise ValueError("Sale quantity must be greater than zero.")
    s_date = sale_date or date.today().isoformat()
    return transaction_repo.record_sale_atomic(
        user["user_id"],
        product_id,
        quantity,
        s_date,
        reference_no,
        db_path=db_path,
    )


def get_purchases(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> list[dict]:
    user = require_authenticated_user(token, secret=secret)
    return transaction_repo.list_purchases(user["user_id"], db_path=db_path)


def get_sales(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> list[dict]:
    user = require_authenticated_user(token, secret=secret)
    return transaction_repo.list_sales(user["user_id"], db_path=db_path)


def get_stock_movements(token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET) -> list[dict]:
    user = require_authenticated_user(token, secret=secret)
    return transaction_repo.list_stock_movements(user["user_id"], db_path=db_path)
