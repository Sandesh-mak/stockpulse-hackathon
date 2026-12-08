from typing import Optional
from config import DB_PATH
from database.db import get_connection, transaction


def create_category(user_id: int, name: str, description: str = "", db_path: str = DB_PATH) -> int:
    with transaction(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO categories (user_id, name, description) VALUES (?, ?, ?);",
            (user_id, name.strip(), description.strip()),
        )
        return int(cur.lastrowid)


def list_categories(user_id: int, db_path: str = DB_PATH) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT id, name, description FROM categories WHERE user_id = ? ORDER BY name ASC;",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def create_supplier(user_id: int, name: str, contact_info: str = "", db_path: str = DB_PATH) -> int:
    with transaction(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO suppliers (user_id, name, contact_info) VALUES (?, ?, ?);",
            (user_id, name.strip(), contact_info.strip()),
        )
        return int(cur.lastrowid)


def list_suppliers(user_id: int, db_path: str = DB_PATH) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT id, name, contact_info FROM suppliers WHERE user_id = ? ORDER BY name ASC;",
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def create_product(
    user_id: int,
    category_id: int,
    supplier_id: int,
    sku: str,
    name: str,
    unit_price: float,
    opening_stock: int,
    min_stock_threshold: int,
    lead_time_days: int = 3,
    db_path: str = DB_PATH,
) -> int:
    with transaction(db_path) as conn:
        cat = conn.execute(
            "SELECT id FROM categories WHERE id = ? AND user_id = ?;", (category_id, user_id)
        ).fetchone()
        if not cat:
            raise ValueError("Invalid category or unauthorized category reference.")

        sup = conn.execute(
            "SELECT id FROM suppliers WHERE id = ? AND user_id = ?;", (supplier_id, user_id)
        ).fetchone()
        if not sup:
            raise ValueError("Invalid supplier or unauthorized supplier reference.")

        cur = conn.execute(
            """
            INSERT INTO products
            (user_id, category_id, supplier_id, sku, name, unit_price, current_stock, min_stock_threshold, lead_time_days)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                user_id,
                category_id,
                supplier_id,
                sku.strip().upper(),
                name.strip(),
                float(unit_price),
                int(opening_stock),
                int(min_stock_threshold),
                int(lead_time_days),
            ),
        )
        product_id = int(cur.lastrowid)
        if opening_stock > 0:
            conn.execute(
                """
                INSERT INTO stock_movements
                (user_id, product_id, movement_type, quantity_change, balance_after, reference_no)
                VALUES (?, ?, 'OPENING', ?, ?, 'OPENING-BAL');
                """,
                (user_id, product_id, int(opening_stock), int(opening_stock)),
            )
        return product_id


def list_products(user_id: int, db_path: str = DB_PATH) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT p.id, p.sku, p.name, p.unit_price, p.current_stock,
                   p.min_stock_threshold, p.lead_time_days,
                   p.category_id, c.name AS category_name,
                   p.supplier_id, s.name AS supplier_name
            FROM products p
            JOIN categories c ON p.category_id = c.id
            JOIN suppliers s ON p.supplier_id = s.id
            WHERE p.user_id = ?
            ORDER BY p.name ASC;
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_product_by_id(user_id: int, product_id: int, db_path: str = DB_PATH) -> Optional[dict]:
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM products WHERE id = ? AND user_id = ?;",
            (product_id, user_id),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def update_product(
    user_id: int,
    product_id: int,
    name: str,
    unit_price: float,
    min_stock_threshold: int,
    lead_time_days: int,
    db_path: str = DB_PATH,
) -> bool:
    with transaction(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE products
            SET name = ?, unit_price = ?, min_stock_threshold = ?, lead_time_days = ?
            WHERE id = ? AND user_id = ?;
            """,
            (name.strip(), float(unit_price), int(min_stock_threshold), int(lead_time_days), product_id, user_id),
        )
        return cur.rowcount > 0


def delete_product(user_id: int, product_id: int, db_path: str = DB_PATH) -> bool:
    with transaction(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM products WHERE id = ? AND user_id = ?;",
            (product_id, user_id),
        )
        return cur.rowcount > 0
