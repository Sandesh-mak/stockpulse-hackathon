from datetime import date
import pandas as pd
import streamlit as st
from config import APP_NAME, DB_PATH
from database.db import init_db
from database.seed_demo import seed_demo_data
from security.auth_security import AuthError
from services import analytics_service, auth_service, catalog_service, inventory_service

st.set_page_config(page_title="StockPulse", page_icon="📦", layout="wide")


def render_auth_screen():
    st.title(APP_NAME)
    st.caption("Local Multi-User Inventory & Replenishment System • JWT Secured • Atomic SQLite")

    with st.expander("🎯 Hackathon Demo Accounts (Pre-Seeded Multi-User Isolation)", expanded=True):
        st.markdown(
            """
            - **User 1 (Electronics Retail):** Username `alpha_store` | Password `alpha123`
            - **User 2 (Office Supplies):** Username `beta_mart` | Password `beta123`
            *(Each account sees only its own products, suppliers, purchases, sales, and reorder analytics.)*
            """
        )

    tab_login, tab_reg = st.tabs(["🔐 Login", "📝 Register New Account"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", type="primary")
            if submitted:
                try:
                    res = auth_service.login_user(username, password, db_path=DB_PATH)
                    st.session_state["jwt_token"] = res["access_token"]
                    st.session_state["current_user"] = res["user"]
                    st.rerun()
                except (AuthError, ValueError) as exc:
                    st.error(str(exc))

    with tab_reg:
        with st.form("register_form"):
            new_user = st.text_input("Username (min 3 chars)")
            new_email = st.text_input("Email")
            new_pw = st.text_input("Password (min 6 chars)", type="password")
            reg_sub = st.form_submit_button("Create Account")
            if reg_sub:
                try:
                    auth_service.register_user(new_user, new_email, new_pw, db_path=DB_PATH)
                    st.success("Account created! Switch to the Login tab to sign in.")
                except ValueError as exc:
                    st.error(str(exc))


def render_workspace(token: str, user: dict):
    with st.sidebar:
        st.header("📦 StockPulse")
        st.write(f"Signed in as **{user['username']}**")
        st.caption(f"User ID: `{user['id']}` • JWT Active")
        window_days = st.selectbox("Demand Window (Days)", [7, 14, 30, 60], index=2)
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state.clear()
            st.rerun()

    st.title("Inventory Operations & Replenishment Workspace")

    products = catalog_service.get_products(token, db_path=DB_PATH)
    categories = catalog_service.get_categories(token, db_path=DB_PATH)
    suppliers = catalog_service.get_suppliers(token, db_path=DB_PATH)
    rop_report = analytics_service.get_replenishment_report(token, window_days=window_days, db_path=DB_PATH)

    low_stock_items = [r for r in rop_report if r["is_low_stock"]]
    reorder_items = [r for r in rop_report if r["needs_reorder"]]
    total_units = sum(p["current_stock"] for p in products)
    stock_value = sum(p["current_stock"] * p["unit_price"] for p in products)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Products", len(products))
    m2.metric("Units in Stock", total_units)
    m3.metric("Inventory Value", f"${stock_value:,.2f}")
    m4.metric("Reorder / Low-Stock", f"{len(reorder_items)} / {len(low_stock_items)}")

    if low_stock_items:
        names = ", ".join(f"{i['name']} ({i['current_stock']}/{i['min_stock_threshold']})" for i in low_stock_items)
        st.warning(f"⚠️ **Low-Stock Alert:** {names}")

    tab_rop, tab_inv, tab_pur, tab_sal, tab_cat, tab_ana = st.tabs(
        [
            "🎯 Smart Reorder & Runway",
            "📋 Products (CRUD)",
            "📥 Purchases (Stock-In)",
            "📤 Sales (Stock-Out)",
            "🗂️ Categories & Suppliers",
            "📊 Analytics & Audit",
        ]
    )

    with tab_rop:
        st.subheader("Dynamic Reorder-Point (ROP) & Stockout Runway Engine")
        st.caption(
            "Formula: ROP = max(Min Threshold, ceil(Avg Daily Demand × Lead Time) + Safety Stock [2 days of demand])."
        )
        if rop_report:
            rop_df = pd.DataFrame(rop_report)[
                [
                    "sku",
                    "name",
                    "supplier_name",
                    "current_stock",
                    "min_stock_threshold",
                    "avg_daily_demand",
                    "reorder_point",
                    "runway_days",
                    "recommended_order_qty",
                    "estimated_order_value",
                    "urgency",
                ]
            ]
            st.dataframe(rop_df, use_container_width=True, hide_index=True)

            actionable = [r for r in rop_report if r["recommended_order_qty"] > 0]
            if actionable:
                csv_data = pd.DataFrame(actionable)[
                    ["sku", "name", "supplier_name", "current_stock", "reorder_point", "recommended_order_qty", "estimated_order_value"]
                ].to_csv(index=False)
                st.download_button(
                    "⬇️ Export Recommended Purchase Order (CSV)",
                    data=csv_data,
                    file_name=f"replenishment_plan_{user['username']}.csv",
                    mime="text/csv",
                )
        else:
            st.info("No products available to analyze.")

    with tab_inv:
        st.subheader("Current Product Catalog")
        if products:
            df = pd.DataFrame(products)[
                [
                    "id",
                    "sku",
                    "name",
                    "category_name",
                    "supplier_name",
                    "unit_price",
                    "current_stock",
                    "min_stock_threshold",
                    "lead_time_days",
                ]
            ]
            st.dataframe(df, use_container_width=True, hide_index=True)

            st.divider()
            col_edit, col_del = st.columns(2)
            with col_edit:
                st.subheader("✏️ Edit Product")
                prod_lookup = {f"{p['sku']} — {p['name']}": p for p in products}
                selected_label = st.selectbox("Select Product to Edit", list(prod_lookup.keys()), key="edit_sel")
                sel_prod = prod_lookup[selected_label]
                with st.form("edit_product_form"):
                    e_name = st.text_input("Product Name", value=sel_prod["name"])
                    e_price = st.number_input("Unit Price ($)", min_value=0.0, value=float(sel_prod["unit_price"]), step=0.5)
                    e_min = st.number_input("Min Stock Threshold", min_value=0, value=int(sel_prod["min_stock_threshold"]), step=1)
                    e_lead = st.number_input("Supplier Lead Time (Days)", min_value=1, value=int(sel_prod["lead_time_days"]), step=1)
                    if st.form_submit_button("Update Product"):
                        try:
                            catalog_service.edit_product(
                                token, sel_prod["id"], e_name, e_price, int(e_min), int(e_lead), db_path=DB_PATH
                            )
                            st.success("Product updated.")
                            st.rerun()
                        except ValueError as exc:
                            st.error(str(exc))

            with col_del:
                st.subheader("🗑️ Delete Product")
                del_label = st.selectbox("Select Product to Delete", list(prod_lookup.keys()), key="del_sel")
                del_prod = prod_lookup[del_label]
                st.caption(f"Deletes `{del_prod['sku']}` and its associated transaction history.")
                if st.button("Confirm Delete Product", type="secondary"):
                    try:
                        catalog_service.remove_product(token, del_prod["id"], db_path=DB_PATH)
                        st.success(f"Deleted '{del_prod['name']}'.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
        else:
            st.info("No products yet. Create a product below.")

        st.divider()
        st.subheader("➕ Add New Product")
        if not categories or not suppliers:
            st.warning("Create at least one Category and one Supplier in the 'Categories & Suppliers' tab first.")
        else:
            with st.form("add_product_form", clear_on_submit=True):
                c1, c2, c3 = st.columns(3)
                sku = c1.text_input("SKU Code (e.g. SKU-101)")
                name = c2.text_input("Product Name")
                unit_price = c3.number_input("Unit Selling Price ($)", min_value=0.0, value=10.0, step=0.5)

                c4, c5, c6, c7, c8 = st.columns(5)
                cat_map = {c["name"]: c["id"] for c in categories}
                sup_map = {s["name"]: s["id"] for s in suppliers}
                sel_cat = c4.selectbox("Category", list(cat_map.keys()))
                sel_sup = c5.selectbox("Default Supplier", list(sup_map.keys()))
                opening_stock = c6.number_input("Opening Stock", min_value=0, value=20, step=1)
                min_thresh = c7.number_input("Min Threshold", min_value=0, value=5, step=1)
                lead_days = c8.number_input("Lead Time (Days)", min_value=1, value=3, step=1)

                if st.form_submit_button("Save Product", type="primary"):
                    try:
                        catalog_service.add_product(
                            token,
                            cat_map[sel_cat],
                            sup_map[sel_sup],
                            sku,
                            name,
                            unit_price,
                            int(opening_stock),
                            int(min_thresh),
                            int(lead_days),
                            db_path=DB_PATH,
                        )
                        st.success(f"Product '{name}' created.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

    with tab_pur:
        st.subheader("Record Incoming Purchase (Stock-In)")
        if not products or not suppliers:
            st.info("Add a product and supplier first.")
        else:
            with st.form("purchase_form", clear_on_submit=True):
                prod_map = {f"{p['sku']} — {p['name']} (Stock: {p['current_stock']})": p["id"] for p in products}
                sup_map = {s["name"]: s["id"] for s in suppliers}
                col1, col2 = st.columns(2)
                sel_p = col1.selectbox("Product", list(prod_map.keys()))
                sel_s = col2.selectbox("Supplier", list(sup_map.keys()))
                col3, col4, col5 = st.columns(3)
                qty = col3.number_input("Quantity Received", min_value=1, value=10, step=1)
                cost = col4.number_input("Unit Purchase Cost ($)", min_value=0.0, value=5.0, step=0.5)
                p_date = col5.date_input("Purchase Date", value=date.today())
                ref = st.text_input("Reference / Invoice #", placeholder="PO-2026-001")

                if st.form_submit_button("Record Purchase", type="primary"):
                    try:
                        res = inventory_service.process_purchase(
                            token, prod_map[sel_p], sup_map[sel_s], int(qty), cost, p_date.isoformat(), ref, db_path=DB_PATH
                        )
                        st.success(f"Purchase recorded! New stock balance: {res['new_stock']} units.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

        purchases = inventory_service.get_purchases(token, db_path=DB_PATH)
        if purchases:
            st.dataframe(pd.DataFrame(purchases), use_container_width=True, hide_index=True)

    with tab_sal:
        st.subheader("Record Customer Sale (Stock-Out)")
        if not products:
            st.info("Add a product first.")
        else:
            with st.form("sale_form", clear_on_submit=True):
                prod_map = {f"{p['sku']} — {p['name']} (Available: {p['current_stock']})": p["id"] for p in products}
                col1, col2, col3 = st.columns(3)
                sel_p = col1.selectbox("Product to Sell", list(prod_map.keys()))
                qty = col2.number_input("Quantity Sold", min_value=1, value=1, step=1)
                s_date = col3.date_input("Sale Date", value=date.today())
                ref = st.text_input("Receipt / Order #", placeholder="INV-2026-001")

                if st.form_submit_button("Complete Sale", type="primary"):
                    try:
                        res = inventory_service.process_sale(
                            token, prod_map[sel_p], int(qty), s_date.isoformat(), ref, db_path=DB_PATH
                        )
                        st.success(f"Sale completed (${res['total_amount']})! Remaining stock: {res['new_stock']}.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

        sales = inventory_service.get_sales(token, db_path=DB_PATH)
        if sales:
            st.dataframe(pd.DataFrame(sales), use_container_width=True, hide_index=True)

    with tab_cat:
        c_left, c_right = st.columns(2)
        with c_left:
            st.subheader("Categories")
            with st.form("cat_form", clear_on_submit=True):
                c_name = st.text_input("Category Name (e.g. Electronics)")
                c_desc = st.text_input("Description")
                if st.form_submit_button("Add Category"):
                    try:
                        catalog_service.add_category(token, c_name, c_desc, db_path=DB_PATH)
                        st.success("Category added.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
            if categories:
                st.dataframe(pd.DataFrame(categories), use_container_width=True, hide_index=True)

        with c_right:
            st.subheader("Suppliers")
            with st.form("sup_form", clear_on_submit=True):
                s_name = st.text_input("Supplier Name (e.g. TechDistributors)")
                s_contact = st.text_input("Contact Phone / Email")
                if st.form_submit_button("Add Supplier"):
                    try:
                        catalog_service.add_supplier(token, s_name, s_contact, db_path=DB_PATH)
                        st.success("Supplier added.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
            if suppliers:
                st.dataframe(pd.DataFrame(suppliers), use_container_width=True, hide_index=True)

    with tab_ana:
        analytics = analytics_service.get_inventory_analytics(token, db_path=DB_PATH)
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Inventory Value by Category")
            if analytics["by_category"]:
                cat_df = pd.DataFrame(analytics["by_category"])
                st.bar_chart(cat_df.set_index("category")["stock_value"])
                st.dataframe(cat_df, use_container_width=True, hide_index=True)
        with c2:
            st.subheader("Daily Sales Revenue Trend")
            if analytics["sales_trend"]:
                trend_df = pd.DataFrame(analytics["sales_trend"])
                st.line_chart(trend_df.set_index("sale_date")["revenue"])
                st.dataframe(trend_df, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("🔒 Database Ledger Reconciliation Check (NFR-05 Proof)")
        reconciliation = analytics_service.verify_ledger_integrity(token, db_path=DB_PATH)
        if reconciliation:
            st.dataframe(pd.DataFrame(reconciliation), use_container_width=True, hide_index=True)

        st.subheader("📜 Immutable Stock Movement Audit Ledger")
        movements = inventory_service.get_stock_movements(token, db_path=DB_PATH)
        if movements:
            st.dataframe(pd.DataFrame(movements), use_container_width=True, hide_index=True)


def main():
    init_db(DB_PATH)
    seed_demo_data(DB_PATH)

    token = st.session_state.get("jwt_token")
    if not token:
        render_auth_screen()
        return

    try:
        verified = auth_service.require_authenticated_user(token)
        user = st.session_state.get("current_user") or {
            "id": verified["user_id"],
            "username": verified["username"],
        }
        render_workspace(token, user)
    except AuthError as exc:
        st.session_state.clear()
        st.warning(str(exc))
        render_auth_screen()


if __name__ == "__main__":
    main()
