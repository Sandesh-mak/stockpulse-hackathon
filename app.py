from __future__ import annotations

import pandas as pd
import streamlit as st

from database.db import init_db
from database.seed_demo import seed_demo_data
from security.auth_security import AuthError
from services import analytics_service, auth_service, catalog_service, inventory_service

st.set_page_config(
    page_title="MakStock — Smart Inventory & Replenishment",
    page_icon="📦",
    layout="wide",
)

# Initialize database & idempotent demo dataset on startup
init_db()
seed_demo_data()


def _logout() -> None:
    for key in ["token", "user"]:
        st.session_state.pop(key, None)
    st.rerun()


def render_auth_screen() -> None:
    st.title("📦 MakStock — Smart Inventory & Replenishment System")
    st.caption("Multi-User Inventory Management, Atomic Stock Ledger & Predictive Reorder-Point Engine")

    with st.expander("🔑 Pre-Seeded Demo Accounts (Click to view credentials)", expanded=True):
        c1, c2 = st.columns(2)
        c1.info("**Demo User 1 (Electronics Store)**\n- Username: `alpha_store`\n- Password: `alpha123`")
        c2.info("**Demo User 2 (Office Supplies)**\n- Username: `beta_mart`\n- Password: `beta123`")

    tab_login, tab_register = st.tabs(["Login", "Register New Account"])

    with tab_login:
        with st.form("login_form"):
            identifier = st.text_input("Username or Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", use_container_width=True)
            if submitted:
                try:
                    res = auth_service.login_user(identifier, password)
                    st.session_state["token"] = res["access_token"]
                    st.session_state["user"] = res["user"]
                    st.rerun()
                except (AuthError, ValueError) as exc:
                    st.error(str(exc))

    with tab_register:
        with st.form("register_form"):
            new_user = st.text_input("Username (min 3 chars)")
            new_email = st.text_input("Email Address")
            new_pass = st.text_input("Password (min 6 chars)", type="password")
            reg_submitted = st.form_submit_button("Create Account", use_container_width=True)
            if reg_submitted:
                try:
                    auth_service.register_user(new_user, new_email, new_pass)
                    st.success("Account created! Switch to the Login tab to sign in.")
                except ValueError as exc:
                    st.error(str(exc))


def render_dashboard(token: str, user: dict) -> None:
    # Sidebar Navigation & Controls
    st.sidebar.title("📦 MakStock")
    st.sidebar.success(f"Logged in as **{user['username']}**")
    window_days = st.sidebar.selectbox(
        "Demand Forecasting Window (Days)",
        options=[7, 14, 30, 60],
        index=2,
    )
    if st.sidebar.button("🚪 Logout", use_container_width=True):
        _logout()

    st.sidebar.divider()
    with st.sidebar.expander("⚠️ Danger Zone (Delete Data)"):
        confirm_reset = st.checkbox("Confirm clearing all my inventory data", key="confirm_reset_data")
        if st.button(
            "🧹 Clear My Inventory Data",
            disabled=not confirm_reset,
            use_container_width=True,
        ):
            try:
                auth_service.reset_user_inventory_data(token)
                st.success("All your inventory data has been deleted.")
                st.rerun()
            except (AuthError, ValueError) as exc:
                st.error(str(exc))

        st.divider()
        confirm_del = st.checkbox("Confirm permanent account deletion", key="confirm_del_acct")
        if st.button(
            "🗑️ Delete My Account & Data",
            type="primary",
            disabled=not confirm_del,
            use_container_width=True,
        ):
            try:
                auth_service.delete_user_account(token)
                _logout()
            except (AuthError, ValueError) as exc:
                st.error(str(exc))

    # Load user-isolated data via service layer
    products = catalog_service.get_products(token)
    categories = catalog_service.get_categories(token)
    suppliers = catalog_service.get_suppliers(token)
    replenishment = analytics_service.get_replenishment_report(token, window_days=window_days)

    # Top KPI Metrics
    total_skus = len(products)
    total_units = sum(int(p.get("current_stock", 0)) for p in products)
    inventory_value = sum(int(p.get("current_stock", 0)) * float(p.get("unit_price", 0.0)) for p in products)
    low_stock_items = [r for r in replenishment if r.get("is_low_stock")]
    reorder_items = [r for r in replenishment if r.get("needs_reorder")]

    st.title(f"MakStock Dashboard — {user['username']}")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Products (SKUs)", total_skus)
    k2.metric("Total Stock Units", total_units)
    k3.metric("Inventory Retail Value", f"${inventory_value:,.2f}")
    k4.metric("Low-Stock / Reorder Alerts", f"{len(low_stock_items)} / {len(reorder_items)}")

    if low_stock_items:
        names = ", ".join(f"{item['name']} ({item['current_stock']} left)" for item in low_stock_items)
        st.warning(f"⚠️ **Low-Stock Alert (`current_stock <= min_threshold`):** {names}")

    tabs = st.tabs([
        "🎯 Smart Reorder & Runway",
        "📦 Products (CRUD)",
        "📥 Purchases (Stock-In)",
        "📤 Sales (Stock-Out)",
        "🏷️ Categories & Suppliers",
        "📊 Analytics & Audit",
    ])

    # TAB 1: Smart Reorder-Point & Stockout Runway Engine
    with tabs[0]:
        st.subheader(f"Predictive Replenishment & Runway ({window_days}-Day Demand Window)")
        st.caption(
            "Formula: ROP = max(Min Threshold, ceil(Avg Daily Demand × Lead Time) + Safety Stock [2 days]). "
            "Fallback: uses Min Threshold when 0 units sold."
        )
        if replenishment:
            df_rep = pd.DataFrame(replenishment)
            preferred_cols = [
                "sku", "name", "category_name", "supplier_name", "current_stock",
                "min_stock_threshold", "avg_daily_demand", "reorder_point",
                "runway_days", "recommended_order_qty", "estimated_reorder_cost", "needs_reorder",
            ]
            display_cols = [c for c in preferred_cols if c in df_rep.columns]
            if not display_cols:
                display_cols = list(df_rep.columns)
            st.dataframe(df_rep[display_cols], use_container_width=True, hide_index=True)

            if "recommended_order_qty" in df_rep.columns:
                to_order = df_rep[df_rep["recommended_order_qty"] > 0]
                if not to_order.empty:
                    csv_bytes = to_order[display_cols].to_csv(index=False).encode("utf-8")
                    st.download_button(
                        "⬇️ Export Recommended Purchase Order (CSV)",
                        data=csv_bytes,
                        file_name=f"makstock_reorder_{user['username']}.csv",
                        mime="text/csv",
                    )
        else:
            st.info("No products found. Add categories, suppliers, and products to generate replenishment insights.")

    # TAB 2: Products CRUD
    with tabs[1]:
        st.subheader("Product Catalog")
        if products:
            df_prod = pd.DataFrame(products)
            prod_cols = [
                c for c in [
                    "id", "sku", "name", "category_name", "supplier_name",
                    "unit_price", "current_stock", "min_stock_threshold", "lead_time_days",
                ]
                if c in df_prod.columns
            ]
            st.dataframe(df_prod[prod_cols or list(df_prod.columns)], use_container_width=True, hide_index=True)

        col_add, col_edit = st.columns(2)
        with col_add:
            st.markdown("#### ➕ Add New Product")
            if not categories or not suppliers:
                st.warning("Create at least one Category and one Supplier first.")
            else:
                with st.form("add_product_form"):
                    cat_map = {c["name"]: c["id"] for c in categories}
                    sup_map = {s["name"]: s["id"] for s in suppliers}
                    sel_cat = st.selectbox("Category", list(cat_map.keys()))
                    sel_sup = st.selectbox("Supplier", list(sup_map.keys()))
                    sku = st.text_input("SKU (Unique per user)")
                    p_name = st.text_input("Product Name")
                    price = st.number_input("Unit Price ($)", min_value=0.01, value=25.0, step=1.0)
                    stock = st.number_input("Opening Stock", min_value=0, value=10, step=1)
                    threshold = st.number_input("Min Stock Threshold", min_value=0, value=5, step=1)
                    lead_time = st.number_input("Supplier Lead Time (Days)", min_value=1, value=3, step=1)
                    if st.form_submit_button("Create Product", use_container_width=True):
                        try:
                            catalog_service.add_product(
                                token, cat_map[sel_cat], sup_map[sel_sup], sku, p_name,
                                float(price), int(stock), int(threshold), int(lead_time)
                            )
                            st.success(f"Product '{p_name}' added!")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))

        with col_edit:
            st.markdown("#### ✏️ Update or Delete Product")
            if products:
                prod_map = {f"{p['sku']} — {p['name']}": p for p in products}
                chosen_label = st.selectbox("Select Product", list(prod_map.keys()))
                chosen = prod_map[chosen_label]
                with st.form("edit_product_form"):
                    u_name = st.text_input("Name", value=chosen["name"])
                    u_price = st.number_input("Unit Price ($)", min_value=0.01, value=float(chosen["unit_price"]))
                    u_thresh = st.number_input("Min Stock Threshold", min_value=0, value=int(chosen["min_stock_threshold"]))
                    u_lead = st.number_input("Lead Time (Days)", min_value=1, value=int(chosen.get("lead_time_days", 3)))
                    b1, b2 = st.columns(2)
                    if b1.form_submit_button("Save Changes", use_container_width=True):
                        try:
                            catalog_service.edit_product(
                                token, int(chosen["id"]), u_name, float(u_price), int(u_thresh), int(u_lead)
                            )
                            st.success("Product updated.")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))
                    if b2.form_submit_button("🗑️ Delete Product", use_container_width=True):
                        try:
                            catalog_service.remove_product(token, int(chosen["id"]))
                            st.success("Product deleted.")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))

    # TAB 3: Purchases (Stock-In)
    with tabs[2]:
        st.subheader("Record Supplier Purchase (Atomic Stock-In)")
        if products and suppliers:
            with st.form("purchase_form"):
                p_options = {f"{p['sku']} — {p['name']} (Current: {p['current_stock']})": p["id"] for p in products}
                s_options = {s["name"]: s["id"] for s in suppliers}
                sel_p = st.selectbox("Product", list(p_options.keys()))
                sel_s = st.selectbox("Supplier", list(s_options.keys()))
                qty = st.number_input("Quantity Purchased", min_value=1, value=10, step=1)
                cost = st.number_input("Unit Purchase Cost ($)", min_value=0.01, value=15.0, step=1.0)
                if st.form_submit_button("Record Purchase & Increase Stock", use_container_width=True):
                    try:
                        res = inventory_service.process_purchase(
                            token, int(p_options[sel_p]), int(s_options[sel_s]), int(qty), float(cost)
                        )
                        st.success(f"Purchase recorded! New stock level: {res['new_stock']} units.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

        purchases = inventory_service.get_purchases(token)
        if purchases:
            st.markdown("#### Recent Purchase History")
            st.dataframe(pd.DataFrame(purchases), use_container_width=True, hide_index=True)

    # TAB 4: Sales (Stock-Out)
    with tabs[3]:
        st.subheader("Record Customer Sale (Atomic Stock-Out with Oversell Guard)")
        if products:
            with st.form("sale_form"):
                p_options = {f"{p['sku']} — {p['name']} (Available: {p['current_stock']})": p["id"] for p in products}
                sel_p = st.selectbox("Product to Sell", list(p_options.keys()))
                qty = st.number_input("Quantity Sold", min_value=1, value=1, step=1)
                if st.form_submit_button("Complete Sale & Deduct Stock", use_container_width=True):
                    try:
                        res = inventory_service.process_sale(token, int(p_options[sel_p]), int(qty))
                        st.success(
                            f"Sale completed (${res['total_amount']:,.2f})! Remaining stock: {res['new_stock']} units."
                        )
                        st.rerun()
                    except ValueError as exc:
                        st.error(f"Transaction Rolled Back: {exc}")

        sales = inventory_service.get_sales(token)
        if sales:
            st.markdown("#### Recent Sales History")
            st.dataframe(pd.DataFrame(sales), use_container_width=True, hide_index=True)

    # TAB 5: Categories & Suppliers
    with tabs[4]:
        c_left, c_right = st.columns(2)
        with c_left:
            st.subheader("Categories")
            with st.form("add_cat_form"):
                cat_name = st.text_input("Category Name")
                cat_desc = st.text_input("Description (optional)")
                if st.form_submit_button("Add Category", use_container_width=True):
                    try:
                        catalog_service.add_category(token, cat_name, cat_desc)
                        st.success("Category added.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
            if categories:
                df_cat_list = pd.DataFrame(categories)
                cat_cols = [c for c in ["id", "name", "description"] if c in df_cat_list.columns]
                st.dataframe(df_cat_list[cat_cols or list(df_cat_list.columns)], use_container_width=True, hide_index=True)

        with c_right:
            st.subheader("Suppliers")
            with st.form("add_sup_form"):
                sup_name = st.text_input("Supplier Name")
                sup_email = st.text_input("Contact Email")
                sup_phone = st.text_input("Phone")
                if st.form_submit_button("Add Supplier", use_container_width=True):
                    try:
                        catalog_service.add_supplier(token, sup_name, sup_email, sup_phone)
                        st.success("Supplier added.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
            if suppliers:
                df_sup_list = pd.DataFrame(suppliers)
                sup_cols = [c for c in ["id", "name", "contact_email", "phone"] if c in df_sup_list.columns]
                st.dataframe(df_sup_list[sup_cols or list(df_sup_list.columns)], use_container_width=True, hide_index=True)

    # TAB 6: Analytics & Audit Ledger
    with tabs[5]:
        st.subheader("Inventory Analytics & Immutable Audit Ledger")
        if hasattr(analytics_service, "get_category_breakdown"):
            cat_summary = analytics_service.get_category_breakdown(token)
        else:
            cat_totals: dict[str, dict] = {}
            for p in products:
                cname = str(p.get("category_name") or "Uncategorized")
                qty_val = int(p.get("current_stock", 0))
                val = qty_val * float(p.get("unit_price", 0.0))
                if cname not in cat_totals:
                    cat_totals[cname] = {"category": cname, "units": 0, "retail_value": 0.0}
                cat_totals[cname]["units"] += qty_val
                cat_totals[cname]["retail_value"] += round(val, 2)
            cat_summary = list(cat_totals.values())

        if cat_summary:
            st.markdown("#### Stock Value by Category")
            df_cat = pd.DataFrame(cat_summary)
            if "category" in df_cat.columns and "retail_value" in df_cat.columns:
                st.bar_chart(df_cat.set_index("category")["retail_value"])
            else:
                st.dataframe(df_cat, use_container_width=True, hide_index=True)

        st.markdown("#### Database Ledger Reconciliation Check")
        st.caption("Verifies that products.current_stock == SUM(stock_movements.quantity_change) for every SKU.")
        movements = inventory_service.get_movements(token) if hasattr(inventory_service, "get_movements") else []
        if hasattr(analytics_service, "verify_ledger_integrity"):
            audit_rows = analytics_service.verify_ledger_integrity(token)
        else:
            mov_sums: dict[int, int] = {}
            for m in movements:
                pid = int(m.get("product_id", 0))
                mov_sums[pid] = mov_sums.get(pid, 0) + int(m.get("quantity_change", 0))
            audit_rows = [
                {
                    "sku": p.get("sku"),
                    "name": p.get("name"),
                    "current_stock": int(p.get("current_stock", 0)),
                    "ledger_sum": mov_sums.get(int(p.get("id", 0)), int(p.get("current_stock", 0))),
                    "status": "VERIFIED"
                    if int(p.get("current_stock", 0)) == mov_sums.get(int(p.get("id", 0)), int(p.get("current_stock", 0)))
                    else "MISMATCH",
                }
                for p in products
            ]
        if audit_rows:
            st.dataframe(pd.DataFrame(audit_rows), use_container_width=True, hide_index=True)

        if movements:
            st.markdown("#### Immutable Stock Movement History")
            st.dataframe(pd.DataFrame(movements), use_container_width=True, hide_index=True)


def main() -> None:
    token = st.session_state.get("token")
    user = st.session_state.get("user")
    if not token or not user:
        render_auth_screen()
        return

    try:
        auth_service.require_authenticated_user(token)
        render_dashboard(token, user)
    except AuthError as exc:
        st.error(f"Session invalid or expired: {exc}")
        _logout()


if __name__ == "__main__":
    main()