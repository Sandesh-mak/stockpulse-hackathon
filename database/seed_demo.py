from datetime import date, timedelta
from config import DB_PATH
from repositories import catalog_repo, transaction_repo, user_repo
from security.auth_security import hash_password


def seed_demo_data(db_path: str = DB_PATH) -> bool:
    """
    Seeds a realistic multi-user demonstration dataset (alpha_store & beta_mart)
    if not already present. Returns True if seeded, False if already exists.
    """
    if user_repo.get_user_by_username("alpha_store", db_path=db_path):
        return False

    today = date.today()

    # --- USER 1: alpha_store (Tech & Electronics Retail) ---
    u1_id = user_repo.create_user(
        "alpha_store", "alpha@demo.local", hash_password("alpha123"), db_path=db_path
    )
    c_elec = catalog_repo.create_category(u1_id, "Electronics", "Gadgets & peripherals", db_path=db_path)
    c_acc = catalog_repo.create_category(u1_id, "Accessories", "Cables, hubs & chargers", db_path=db_path)

    s_apex = catalog_repo.create_supplier(u1_id, "Apex Tech Distributors", "orders@apextech.local", db_path=db_path)
    s_nova = catalog_repo.create_supplier(u1_id, "Nova Peripherals Ltd", "supply@novaperiph.local", db_path=db_path)

    p1 = catalog_repo.create_product(
        u1_id, c_elec, s_apex, "ALP-KB01", "Mechanical Keyboard RGB", 75.0, 12, 8, 4, db_path=db_path
    )
    p2 = catalog_repo.create_product(
        u1_id, c_elec, s_nova, "ALP-MS02", "Wireless Ergonomic Mouse", 35.0, 25, 10, 3, db_path=db_path
    )
    p3 = catalog_repo.create_product(
        u1_id, c_acc, s_nova, "ALP-HB03", "USB-C 7-in-1 Hub", 45.0, 6, 8, 5, db_path=db_path
    )
    p4 = catalog_repo.create_product(
        u1_id, c_acc, s_apex, "ALP-CH04", "65W GaN Fast Charger", 30.0, 40, 12, 3, db_path=db_path
    )

    transaction_repo.record_purchase_atomic(
        u1_id, p1, s_apex, 10, 48.0, (today - timedelta(days=14)).isoformat(), "PO-ALP-101", db_path=db_path
    )
    transaction_repo.record_purchase_atomic(
        u1_id, p3, s_nova, 8, 26.0, (today - timedelta(days=10)).isoformat(), "PO-ALP-102", db_path=db_path
    )

    transaction_repo.record_sale_atomic(
        u1_id, p1, 6, (today - timedelta(days=9)).isoformat(), "INV-ALP-501", db_path=db_path
    )
    transaction_repo.record_sale_atomic(
        u1_id, p1, 9, (today - timedelta(days=3)).isoformat(), "INV-ALP-502", db_path=db_path
    )
    transaction_repo.record_sale_atomic(
        u1_id, p2, 12, (today - timedelta(days=5)).isoformat(), "INV-ALP-503", db_path=db_path
    )
    transaction_repo.record_sale_atomic(
        u1_id, p3, 9, (today - timedelta(days=2)).isoformat(), "INV-ALP-504", db_path=db_path
    )
    transaction_repo.record_sale_atomic(
        u1_id, p4, 5, (today - timedelta(days=1)).isoformat(), "INV-ALP-505", db_path=db_path
    )

    # --- USER 2: beta_mart (Office & Stationery Supply) ---
    u2_id = user_repo.create_user(
        "beta_mart", "beta@demo.local", hash_password("beta123"), db_path=db_path
    )
    c_paper = catalog_repo.create_category(u2_id, "Paper Goods", "Printing & notebooks", db_path=db_path)
    c_desk = catalog_repo.create_category(u2_id, "Desk Organizers", "Trays & holders", db_path=db_path)

    s_prime = catalog_repo.create_supplier(u2_id, "Prime Paper Mills", "sales@primepaper.local", db_path=db_path)

    bp1 = catalog_repo.create_product(
        u2_id, c_paper, s_prime, "BET-A401", "A4 Copy Paper Box (5 Reams)", 22.0, 18, 10, 2, db_path=db_path
    )
    bp2 = catalog_repo.create_product(
        u2_id, c_desk, s_prime, "BET-OR02", "Mesh Desk Organizer Set", 18.0, 4, 6, 4, db_path=db_path
    )

    transaction_repo.record_purchase_atomic(
        u2_id, bp1, s_prime, 12, 14.5, (today - timedelta(days=8)).isoformat(), "PO-BET-201", db_path=db_path
    )
    transaction_repo.record_sale_atomic(
        u2_id, bp1, 15, (today - timedelta(days=4)).isoformat(), "INV-BET-801", db_path=db_path
    )
    transaction_repo.record_sale_atomic(
        u2_id, bp2, 2, (today - timedelta(days=1)).isoformat(), "INV-BET-802", db_path=db_path
    )

    return True
