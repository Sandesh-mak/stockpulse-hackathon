import pytest
from database.db import init_db
from security.auth_security import AuthError, create_access_token, decode_access_token, hash_password, verify_password
from services import analytics_service, auth_service, catalog_service, inventory_service

TEST_SECRET = "isolated-pytest-jwt-secret-key-2026"

@pytest.fixture
def isolated_db(tmp_path):
    db_file = str(tmp_path / "isolated_test.db")
    init_db(db_file)
    return db_file

def _register_and_login(db_path: str, username: str, email: str, password: str = "secret123"):
    user = auth_service.register_user(username, email, password, db_path=db_path)
    auth = auth_service.login_user(username, password, db_path=db_path, secret=TEST_SECRET)
    return user["id"], auth["access_token"]

def test_password_hashing_and_verification():
    hashed = hash_password("StrongPass99")
    assert hashed != "StrongPass99"
    assert verify_password("StrongPass99", hashed) is True
    assert verify_password("WrongPass", hashed) is False

def test_jwt_claims_and_validation():
    token = create_access_token(user_id=42, username="tester", secret=TEST_SECRET, expires_minutes=15)
    claims = decode_access_token(token, secret=TEST_SECRET)
    assert claims["user_id"] == 42
    assert claims["username"] == "tester"
    assert "iat" in claims and "exp" in claims

def test_jwt_rejects_invalid_tokens():
    with pytest.raises(AuthError):
        decode_access_token("", secret=TEST_SECRET)
    with pytest.raises(AuthError):
        decode_access_token("bad.token.here", secret=TEST_SECRET)
    expired = create_access_token(user_id=1, username="u1", secret=TEST_SECRET, expires_minutes=-5)
    with pytest.raises(AuthError):
        decode_access_token(expired, secret=TEST_SECRET)
    valid = create_access_token(user_id=1, username="u1", secret=TEST_SECRET, expires_minutes=10)
    with pytest.raises(AuthError):
        decode_access_token(valid, secret="wrong-secret")

def test_product_validation_and_thresholds(isolated_db):
    _, token = _register_and_login(isolated_db, "alice", "alice@test.local")
    cat_id = catalog_service.add_category(token, "Hardware", db_path=isolated_db, secret=TEST_SECRET)
    sup_id = catalog_service.add_supplier(token, "GlobalSupply", db_path=isolated_db, secret=TEST_SECRET)
    with pytest.raises(ValueError):
        catalog_service.add_product(token, cat_id, sup_id, "BAD", "Bad", -5.0, 10, 5, 3, db_path=isolated_db, secret=TEST_SECRET)
    catalog_service.add_product(token, cat_id, sup_id, "ABOVE", "Above", 10.0, 10, 5, 3, db_path=isolated_db, secret=TEST_SECRET)
    catalog_service.add_product(token, cat_id, sup_id, "EQUAL", "Equal", 10.0, 5, 5, 3, db_path=isolated_db, secret=TEST_SECRET)
    catalog_service.add_product(token, cat_id, sup_id, "BELOW", "Below", 10.0, 2, 5, 3, db_path=isolated_db, secret=TEST_SECRET)
    report = {r["sku"]: r for r in analytics_service.get_replenishment_report(token, db_path=isolated_db, secret=TEST_SECRET)}
    assert report["ABOVE"]["is_low_stock"] is False
    assert report["EQUAL"]["is_low_stock"] is True
    assert report["BELOW"]["is_low_stock"] is True

def test_purchase_and_sale_stock_updates(isolated_db):
    _, token = _register_and_login(isolated_db, "bob", "bob@test.local")
    cat_id = catalog_service.add_category(token, "Cables", db_path=isolated_db, secret=TEST_SECRET)
    sup_id = catalog_service.add_supplier(token, "WireCo", db_path=isolated_db, secret=TEST_SECRET)
    prod_id = catalog_service.add_product(token, cat_id, sup_id, "CBL-01", "HDMI", 15.0, 10, 4, 2, db_path=isolated_db, secret=TEST_SECRET)
    assert inventory_service.process_purchase(token, prod_id, sup_id, 15, 8.0, db_path=isolated_db, secret=TEST_SECRET)["new_stock"] == 25
    assert inventory_service.process_sale(token, prod_id, 7, db_path=isolated_db, secret=TEST_SECRET)["new_stock"] == 18

def test_reorder_point_rules():
    normal = analytics_service.calculate_reorder_metrics(8, 5, 3, 60, 30, 20.0)
    assert normal["reorder_point"] == 10 and normal["needs_reorder"] is True
    fallback = analytics_service.calculate_reorder_metrics(12, 5, 3, 0, 30, 20.0)
    assert fallback["reorder_point"] == 5 and fallback["runway_days"] is None
    with pytest.raises(ValueError):
        analytics_service.calculate_reorder_metrics(10, 5, 0, 10)

def test_cross_user_isolation(isolated_db):
    _, token_a = _register_and_login(isolated_db, "user_a", "a@test.local")
    _, token_b = _register_and_login(isolated_db, "user_b", "b@test.local")
    cat_a = catalog_service.add_category(token_a, "PrivCat", db_path=isolated_db, secret=TEST_SECRET)
    sup_a = catalog_service.add_supplier(token_a, "PrivSup", db_path=isolated_db, secret=TEST_SECRET)
    prod_a = catalog_service.add_product(token_a, cat_a, sup_a, "PRIV-01", "Secret", 50.0, 20, 5, 3, db_path=isolated_db, secret=TEST_SECRET)
    assert catalog_service.get_products(token_b, db_path=isolated_db, secret=TEST_SECRET) == []
    with pytest.raises(ValueError):
        inventory_service.process_sale(token_b, prod_a, 1, db_path=isolated_db, secret=TEST_SECRET)

def test_atomic_rollback_and_ledger_integrity(isolated_db):
    _, token = _register_and_login(isolated_db, "merchant", "m@test.local")
    cat_id = catalog_service.add_category(token, "Gadgets", db_path=isolated_db, secret=TEST_SECRET)
    sup_id = catalog_service.add_supplier(token, "TechHub", db_path=isolated_db, secret=TEST_SECRET)
    prod_id = catalog_service.add_product(token, cat_id, sup_id, "GDG-01", "Watch", 100.0, 5, 2, 3, db_path=isolated_db, secret=TEST_SECRET)
    with pytest.raises(ValueError, match="Insufficient stock"):
        inventory_service.process_sale(token, prod_id, 10, db_path=isolated_db, secret=TEST_SECRET)
    assert inventory_service.get_sales(token, db_path=isolated_db, secret=TEST_SECRET) == []
    assert analytics_service.verify_ledger_integrity(token, db_path=isolated_db, secret=TEST_SECRET)[0]["status"] == "VERIFIED"
