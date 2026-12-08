import math
from datetime import date, timedelta
from config import DB_PATH, JWT_SECRET
from database.db import get_connection
from services.auth_service import require_authenticated_user


def calculate_reorder_metrics(
    current_stock: int,
    min_stock_threshold: int,
    lead_time_days: int,
    total_units_sold: int,
    window_days: int = 30,
    unit_price: float = 0.0,
) -> dict:
    """
    Documented Replenishment Rule (FR-09):
    - If demand history exists (total_units_sold > 0 and window_days > 0):
        avg_daily_demand = total_units_sold / window_days
        safety_stock = ceil(avg_daily_demand * 2)
        reorder_point = ceil(avg_daily_demand * max(lead_time_days, 1)) + safety_stock
        runway_days = round(current_stock / avg_daily_demand, 1)
    - Fallback rule when demand history is zero:
        reorder_point = min_stock_threshold
        runway_days = None (No recent sales)
    """
    if lead_time_days <= 0:
        raise ValueError("Lead time days must be greater than zero.")
    if window_days <= 0:
        raise ValueError("Analysis window days must be greater than zero.")

    is_low_stock = current_stock <= min_stock_threshold

    if total_units_sold > 0:
        avg_daily_demand = total_units_sold / window_days
        safety_stock = math.ceil(avg_daily_demand * 2)
        dynamic_rop = math.ceil(avg_daily_demand * lead_time_days) + safety_stock
        effective_rop = max(dynamic_rop, min_stock_threshold)
        runway_days = round(current_stock / avg_daily_demand, 1)
        rule_used = "Demand-Driven ROP"
    else:
        avg_daily_demand = 0.0
        safety_stock = 0
        effective_rop = min_stock_threshold
        runway_days = None
        rule_used = "Threshold Fallback (No Sales)"

    needs_reorder = current_stock <= effective_rop
    target_stock = effective_rop + math.ceil(avg_daily_demand * 7) if total_units_sold > 0 else (min_stock_threshold * 2)
    recommended_order_qty = max(0, target_stock - current_stock) if needs_reorder else 0
    estimated_order_value = round(recommended_order_qty * unit_price, 2)

    if current_stock == 0:
        urgency = "CRITICAL (Out of Stock)"
    elif is_low_stock:
        urgency = "HIGH (Below Min Threshold)"
    elif needs_reorder:
        urgency = "MEDIUM (Reorder Point Reached)"
    else:
        urgency = "HEALTHY"

    return {
        "avg_daily_demand": round(avg_daily_demand, 2),
        "safety_stock": safety_stock,
        "reorder_point": effective_rop,
        "runway_days": runway_days,
        "is_low_stock": is_low_stock,
        "needs_reorder": needs_reorder,
        "recommended_order_qty": recommended_order_qty,
        "estimated_order_value": estimated_order_value,
        "urgency": urgency,
        "rule_used": rule_used,
    }


def get_replenishment_report(
    token: str, window_days: int = 30, db_path: str = DB_PATH, secret: str = JWT_SECRET
) -> list[dict]:
    user = require_authenticated_user(token, secret=secret)
    user_id = user["user_id"]
    cutoff_date = (date.today() - timedelta(days=window_days)).isoformat()

    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT p.id, p.sku, p.name, c.name AS category_name, s.name AS supplier_name,
                   p.unit_price, p.current_stock, p.min_stock_threshold, p.lead_time_days,
                   COALESCE((
                       SELECT SUM(sa.quantity)
                       FROM sales sa
                       WHERE sa.product_id = p.id AND sa.user_id = ? AND sa.sale_date >= ?
                   ), 0) AS units_sold_window
            FROM products p
            JOIN categories c ON p.category_id = c.id
            JOIN suppliers s ON p.supplier_id = s.id
            WHERE p.user_id = ?
            ORDER BY p.current_stock ASC, p.name ASC;
            """,
            (user_id, cutoff_date, user_id),
        ).fetchall()

        report = []
        for r in rows:
            item = dict(r)
            metrics = calculate_reorder_metrics(
                current_stock=item["current_stock"],
                min_stock_threshold=item["min_stock_threshold"],
                lead_time_days=item["lead_time_days"],
                total_units_sold=item["units_sold_window"],
                window_days=window_days,
                unit_price=item["unit_price"],
            )
            item.update(metrics)
            report.append(item)
        return report
    finally:
        conn.close()


def get_inventory_analytics(
    token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET
) -> dict:
    user = require_authenticated_user(token, secret=secret)
    user_id = user["user_id"]
    conn = get_connection(db_path)
    try:
        category_rows = conn.execute(
            """
            SELECT c.name AS category,
                   COUNT(p.id) AS product_count,
                   COALESCE(SUM(p.current_stock), 0) AS total_units,
                   ROUND(COALESCE(SUM(p.current_stock * p.unit_price), 0), 2) AS stock_value
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.id AND p.user_id = ?
            WHERE c.user_id = ?
            GROUP BY c.id, c.name
            ORDER BY stock_value DESC;
            """,
            (user_id, user_id),
        ).fetchall()

        sales_trend_rows = conn.execute(
            """
            SELECT sale_date,
                   SUM(quantity) AS units_sold,
                   ROUND(SUM(quantity * unit_price), 2) AS revenue
            FROM sales
            WHERE user_id = ?
            GROUP BY sale_date
            ORDER BY sale_date ASC;
            """,
            (user_id,),
        ).fetchall()

        top_products_rows = conn.execute(
            """
            SELECT p.sku, p.name,
                   COALESCE(SUM(sa.quantity), 0) AS total_sold,
                   ROUND(COALESCE(SUM(sa.quantity * sa.unit_price), 0), 2) AS total_revenue
            FROM products p
            LEFT JOIN sales sa ON sa.product_id = p.id AND sa.user_id = ?
            WHERE p.user_id = ?
            GROUP BY p.id, p.sku, p.name
            ORDER BY total_sold DESC, total_revenue DESC;
            """,
            (user_id, user_id),
        ).fetchall()

        return {
            "by_category": [dict(r) for r in category_rows],
            "sales_trend": [dict(r) for r in sales_trend_rows],
            "top_products": [dict(r) for r in top_products_rows],
        }
    finally:
        conn.close()


def verify_ledger_integrity(
    token: str, db_path: str = DB_PATH, secret: str = JWT_SECRET
) -> list[dict]:
    """
    Verifies NFR-05 Data Integrity: compares products.current_stock against
    the exact sum of immutable stock_movements for each product.
    """
    user = require_authenticated_user(token, secret=secret)
    user_id = user["user_id"]
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT p.id, p.sku, p.name, p.current_stock,
                   COALESCE(SUM(sm.quantity_change), 0) AS ledger_sum
            FROM products p
            LEFT JOIN stock_movements sm ON sm.product_id = p.id AND sm.user_id = ?
            WHERE p.user_id = ?
            GROUP BY p.id, p.sku, p.name, p.current_stock
            ORDER BY p.sku ASC;
            """,
            (user_id, user_id),
        ).fetchall()

        results = []
        for r in rows:
            d = dict(r)
            d["status"] = "VERIFIED" if d["current_stock"] == d["ledger_sum"] else "MISMATCH"
            results.append(d)
        return results
    finally:
        conn.close()
