from config import DB_PATH
from database.db import get_connection, transaction


def record_purchase_atomic(
    user_id: int,
    product_id: int,
    supplier_id: int,
    quantity: int,
    unit_cost: float,
    purchase_date: str,
    reference_no: str = "",
    db_path: str = DB_PATH,
) -> dict:
    with transaction(db_path) as conn:
        prod = conn.execute(
            "SELECT id, current_stock FROM products WHERE id = ? AND user_id = ?;",
            (product_id, user_id),
        ).fetchone()
        if not prod:
            raise ValueError("Product not found or access denied.")

        sup = conn.execute(
            "SELECT id FROM suppliers WHERE id = ? AND user_id = ?;",
            (supplier_id, user_id),
        ).fetchone()
        if not sup:
            raise ValueError("Supplier not found or access denied.")

        new_stock = int(prod["current_stock"]) + int(quantity)
        cur = conn.execute(
            """
            INSERT INTO purchases (user_id, product_id, supplier_id, quantity, unit_cost, purchase_date, reference_no)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (user_id, product_id, supplier_id, int(quantity), float(unit_cost), purchase_date, reference_no.strip()),
        )
        purchase_id = int(cur.lastrowid)

        conn.execute(
            "UPDATE products SET current_stock = ? WHERE id = ? AND user_id = ?;",
            (new_stock, product_id, user_id),
        )

        conn.execute(
            """
            INSERT INTO stock_movements (user_id, product_id, movement_type, quantity_change, balance_after, reference_no)
            VALUES (?, ?, 'PURCHASE', ?, ?, ?);
            """,
            (user_id, product_id, int(quantity), new_stock, reference_no.strip() or f"PUR-{purchase_id}"),
        )
        return {"purchase_id": purchase_id, "new_stock": new_stock}


def record_sale_atomic(
    user_id: int,
    product_id: int,
    quantity: int,
    sale_date: str,
    reference_no: str = "",
    db_path: str = DB_PATH,
) -> dict:
    with transaction(db_path) as conn:
        prod = conn.execute(
            "SELECT id, name, current_stock, unit_price FROM products WHERE id = ? AND user_id = ?;",
            (product_id, user_id),
        ).fetchone()
        if not prod:
            raise ValueError("Product not found or access denied.")

        available = int(prod["current_stock"])
        if int(quantity) > available:
            raise ValueError(
                f"Insufficient stock for '{prod['name']}'. Available: {available}, Requested: {quantity}."
            )

        new_stock = available - int(quantity)
        unit_price = float(prod["unit_price"])

        cur = conn.execute(
            """
            INSERT INTO sales (user_id, product_id, quantity, unit_price, sale_date, reference_no)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (user_id, product_id, int(quantity), unit_price, sale_date, reference_no.strip()),
        )
        sale_id = int(cur.lastrowid)

        conn.execute(
            "UPDATE products SET current_stock = ? WHERE id = ? AND user_id = ?;",
            (new_stock, product_id, user_id),
        )

        conn.execute(
            """
            INSERT INTO stock_movements (user_id, product_id, movement_type, quantity_change, balance_after, reference_no)
            VALUES (?, ?, 'SALE', ?, ?, ?);
            """,
            (user_id, product_id, -int(quantity), new_stock, reference_no.strip() or f"SAL-{sale_id}"),
        )
        return {"sale_id": sale_id, "new_stock": new_stock, "total_amount": round(unit_price * int(quantity), 2)}


def list_purchases(user_id: int, db_path: str = DB_PATH) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT pu.id, pu.purchase_date, p.sku, p.name AS product_name,
                   s.name AS supplier_name, pu.quantity, pu.unit_cost,
                   ROUND(pu.quantity * pu.unit_cost, 2) AS total_cost, pu.reference_no
            FROM purchases pu
            JOIN products p ON pu.product_id = p.id
            JOIN suppliers s ON pu.supplier_id = s.id
            WHERE pu.user_id = ?
            ORDER BY pu.purchase_date DESC, pu.id DESC;
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_sales(user_id: int, db_path: str = DB_PATH) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT sa.id, sa.sale_date, p.sku, p.name AS product_name,
                   sa.quantity, sa.unit_price,
                   ROUND(sa.quantity * sa.unit_price, 2) AS total_revenue, sa.reference_no
            FROM sales sa
            JOIN products p ON sa.product_id = p.id
            WHERE sa.user_id = ?
            ORDER BY sa.sale_date DESC, sa.id DESC;
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_stock_movements(user_id: int, db_path: str = DB_PATH) -> list[dict]:
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT sm.id, sm.created_at, p.sku, p.name AS product_name,
                   sm.movement_type, sm.quantity_change, sm.balance_after, sm.reference_no
            FROM stock_movements sm
            JOIN products p ON sm.product_id = p.id
            WHERE sm.user_id = ?
            ORDER BY sm.id DESC;
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
