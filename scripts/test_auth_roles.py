import sys
import json
from pathlib import Path

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.models import db, User, Bin, Zone, Alert, CollectionRecord
from scripts.test_helpers import create_csrf_client


def test_auth_and_rbac():
    print("\n" + "=" * 75)
    print(" [ECO-SMART] Complete Authentication & Role-Based Access Control Test Suite")
    print("=" * 75)

    app = create_app("development")
    client = create_csrf_client(app)

    with app.app_context():
        admin = User.query.filter_by(username="admin").first()
        staff = User.query.filter_by(username="staff_john").first()
        citizen = User.query.filter_by(username="citizen_alice").first()
        test_bin = Bin.query.first()

    # -------------------------------------------------------------------------
    # PART 1: PASSWORD HASHING & WERKZEUG VERIFICATION
    # -------------------------------------------------------------------------
    print("\n[PART 1] Verifying Password Hashing & Werkzeug Security...")
    with app.app_context():
        users = User.query.all()
        for u in users:
            assert u.password_hash is not None, f"User {u.username} has no password hash!"
            assert not u.password_hash.startswith("Admin@"), f"User {u.username} password stored in plaintext!"
            assert not u.password_hash.startswith("Staff@"), f"User {u.username} password stored in plaintext!"
            assert not u.password_hash.startswith("Citizen@"), f"User {u.username} password stored in plaintext!"
            # Verify hashing algorithm prefix (scrypt or pbkdf2)
            assert any(u.password_hash.startswith(p) for p in ["scrypt:", "pbkdf2:"]), \
                f"Password hash for {u.username} does not use standard Werkzeug secure format: {u.password_hash[:20]}"
        
        # Test password check helper
        assert admin.check_password("Admin@123") is True
        assert admin.check_password("WrongPassword999") is False
        assert staff.check_password("Staff@123") is True
        assert citizen.check_password("Citizen@123") is True
    print("  --> Passed: All passwords securely hashed using Werkzeug scrypt/pbkdf2. Plaintext is never stored.")

    # -------------------------------------------------------------------------
    # PART 2: UNAUTHENTICATED REQUESTS & ROUTE PROTECTION
    # -------------------------------------------------------------------------
    print("\n[PART 2] Verifying Protection on Unauthenticated Requests...")
    
    # Web views must redirect to login
    for route in ["/admin/dashboard", "/staff/dashboard", "/citizen/dashboard", "/users", "/settings"]:
        res = client.get(route)
        assert res.status_code == 302, f"Expected 302 redirect for {route}, got {res.status_code}"
        assert "/login" in res.headers["Location"], f"Expected redirect to /login for {route}"
        print(f"  --> Protected: {route} redirects unauthenticated user to {res.headers['Location']}")

    # API endpoints must return 401 Unauthorized JSON
    api_res = client.post("/api/v1/classify")
    assert api_res.status_code == 401, f"Expected 401 for /api/v1/classify, got {api_res.status_code}"
    api_data = json.loads(api_res.data)
    assert api_data.get("status_code") == 401
    print("  --> Protected: /api/v1/classify returns 401 Unauthorized JSON when unauthenticated.")

    # -------------------------------------------------------------------------
    # PART 3: CITIZEN ROLE TESTING & BOUNDARY ENFORCEMENT
    # -------------------------------------------------------------------------
    print("\n[PART 3] Testing Citizen Role Access & Authorization Boundaries...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(citizen.id)

    # Allowed routes for Citizen
    res_cit_dash = client.get("/citizen/dashboard")
    assert res_cit_dash.status_code == 200, "Citizen should access /citizen/dashboard"
    res_scanner = client.get("/scanner")
    assert res_scanner.status_code == 200, "Citizen should access /scanner"
    res_reports = client.get("/reports")
    assert res_reports.status_code == 200, "Citizen should access /reports"
    print("  --> Allowed: Citizen successfully accessed /citizen/dashboard, /scanner, and /reports.")

    # Forbidden routes for Citizen
    res_admin_dash = client.get("/admin/dashboard")
    assert res_admin_dash.status_code == 403, f"Citizen must be 403 Forbidden from /admin/dashboard, got {res_admin_dash.status_code}"

    res_staff_dash = client.get("/staff/dashboard")
    assert res_staff_dash.status_code == 403, f"Citizen must be 403 Forbidden from /staff/dashboard, got {res_staff_dash.status_code}"

    res_users = client.get("/users")
    assert res_users.status_code == 403, f"Citizen must be 403 Forbidden from /users, got {res_users.status_code}"

    res_new_bin = client.post("/bins/new", data={"bin_code": "BIN-HACK-01"})
    assert res_new_bin.status_code == 403, f"Citizen must be 403 Forbidden from creating bins, got {res_new_bin.status_code}"

    res_del_bin = client.post(f"/bins/{test_bin.id}/delete")
    assert res_del_bin.status_code == 403, f"Citizen must be 403 Forbidden from deleting bins, got {res_del_bin.status_code}"

    res_update_fill = client.post(f"/bins/{test_bin.id}/update-fill", data={"fill_level": 50})
    assert res_update_fill.status_code == 403, f"Citizen must be 403 Forbidden from updating bin fill, got {res_update_fill.status_code}"

    res_empty_bin = client.post(f"/bins/{test_bin.id}/empty")
    assert res_empty_bin.status_code == 403, f"Citizen must be 403 Forbidden from emptying bins, got {res_empty_bin.status_code}"

    res_new_col = client.post("/collections/new", data={"bin_id": test_bin.id})
    assert res_new_col.status_code == 403, f"Citizen must be 403 Forbidden from scheduling collections, got {res_new_col.status_code}"
    print("  --> Enforced: Citizen strictly blocked (403 Forbidden) from administrative and staff endpoints.")

    # -------------------------------------------------------------------------
    # PART 4: SANITATION STAFF ROLE TESTING & BOUNDARY ENFORCEMENT
    # -------------------------------------------------------------------------
    print("\n[PART 4] Testing Sanitation Staff Role Access & Operational Tasks...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(staff.id)

    # Allowed routes for Staff
    res_staff_ok = client.get("/staff/dashboard")
    assert res_staff_ok.status_code == 200, "Staff should access /staff/dashboard"
    res_bins_ok = client.get("/bins")
    assert res_bins_ok.status_code == 200, "Staff should access /bins"
    res_alerts_ok = client.get("/alerts")
    assert res_alerts_ok.status_code == 200, "Staff should access /alerts"

    # Staff operations: update fill and mark emptied
    res_staff_fill = client.post(f"/bins/{test_bin.id}/update-fill", data={"fill_level": 75.0, "battery_level": 90.0}, follow_redirects=True)
    assert res_staff_fill.status_code == 200
    with app.app_context():
        tb = Bin.query.get(test_bin.id)
        assert tb.current_fill_level == 75.0
    print("  --> Allowed: Staff successfully updated bin fill percentage to 75.0%.")

    res_staff_empty = client.post(f"/bins/{test_bin.id}/empty", data={"weight_kg": 28.5}, follow_redirects=True)
    assert res_staff_empty.status_code == 200
    with app.app_context():
        tb_emptied = Bin.query.get(test_bin.id)
        assert tb_emptied.current_fill_level == 0.0
        assert tb_emptied.status == "active"
    print("  --> Allowed: Staff successfully marked bin as emptied (reset fill to 0.0%).")

    # Forbidden routes for Staff
    res_staff_admin = client.get("/admin/dashboard")
    assert res_staff_admin.status_code == 403, f"Staff must be 403 Forbidden from /admin/dashboard, got {res_staff_admin.status_code}"

    res_staff_users = client.get("/users")
    assert res_staff_users.status_code == 403, f"Staff must be 403 Forbidden from /users, got {res_staff_users.status_code}"

    res_staff_del_bin = client.post(f"/bins/{test_bin.id}/delete")
    assert res_staff_del_bin.status_code == 403, f"Staff must be 403 Forbidden from deleting bins, got {res_staff_del_bin.status_code}"
    print("  --> Enforced: Staff strictly blocked (403 Forbidden) from user management and bin deletion.")

    # -------------------------------------------------------------------------
    # PART 5: ADMINISTRATOR ROLE TESTING & FULL PRIVILEGES
    # -------------------------------------------------------------------------
    print("\n[PART 5] Testing Administrator Role & Full System Privileges...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin.id)

    # Admin accesses dashboard, users, and analytics
    assert client.get("/admin/dashboard").status_code == 200
    assert client.get("/users").status_code == 200
    assert client.get("/analytics").status_code == 200
    print("  --> Allowed: Admin successfully accessed /admin/dashboard, /users, and /analytics.")

    # Admin creates a new bin
    res_adm_new_bin = client.post("/bins/new", data={
        "bin_code": "BIN-ADM-TEST",
        "zone_id": 1,
        "name": "Admin Test Receptacle",
        "waste_type": "general",
        "capacity_liters": 120,
        "current_fill_level": 5.0,
        "battery_level": 99.0,
        "latitude": 12.9720,
        "longitude": 77.5950,
        "address": "Admin Boulevard",
    }, follow_redirects=True)
    assert res_adm_new_bin.status_code == 200
    with app.app_context():
        created_adm_bin = Bin.query.filter_by(bin_code="BIN-ADM-TEST").first()
        assert created_adm_bin is not None
    print(f"  --> Allowed: Admin registered new bin '{created_adm_bin.bin_code}'.")

    # Admin updates the bin
    res_adm_edit_bin = client.post(f"/bins/{created_adm_bin.id}/edit", data={
        "name": "Updated Receptacle Name",
        "waste_type": "organic",
        "capacity_liters": 240,
        "address": "Updated Address 99",
    }, follow_redirects=True)
    assert res_adm_edit_bin.status_code == 200
    with app.app_context():
        updated_adm_bin = Bin.query.get(created_adm_bin.id)
        assert updated_adm_bin.name == "Updated Receptacle Name"
        assert updated_adm_bin.capacity_liters == 240.0
    print("  --> Allowed: Admin updated bin parameters.")

    # Admin deletes the bin
    res_adm_del_bin = client.post(f"/bins/{created_adm_bin.id}/delete", follow_redirects=True)
    assert res_adm_del_bin.status_code == 200
    with app.app_context():
        assert Bin.query.filter_by(bin_code="BIN-ADM-TEST").first() is None
    print("  --> Allowed: Admin successfully deleted bin.")

    # Admin manages users: create, toggle, and delete
    res_adm_new_user = client.post("/users/new", data={
        "username": "temp_driver",
        "email": "driver_temp@ecosmart.gov",
        "full_name": "Temporary Driver",
        "role": "staff",
        "phone": "+1-555-0999",
        "password": "TempPassword@123",
    }, follow_redirects=True)
    assert res_adm_new_user.status_code == 200
    with app.app_context():
        temp_u = User.query.filter_by(username="temp_driver").first()
        assert temp_u is not None
        assert temp_u.is_active is True
    print("  --> Allowed: Admin registered new staff account 'temp_driver'.")

    # Toggle active status
    client.post(f"/users/{temp_u.id}/toggle-status", follow_redirects=True)
    with app.app_context():
        t_user = User.query.get(temp_u.id)
        assert t_user.is_active is False
    print("  --> Allowed: Admin deactivated account.")

    # Deactivated account cannot log in
    client.get("/logout")
    deact_login = client.post("/login", data={"username": "temp_driver", "password": "TempPassword@123"}, follow_redirects=True)
    assert b"deactivated" in deact_login.data
    print("  --> Enforced: Deactivated user account is prevented from logging in.")

    # Admin deletes the user
    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin.id)
    client.post(f"/users/{temp_u.id}/delete", follow_redirects=True)
    with app.app_context():
        assert User.query.filter_by(username="temp_driver").first() is None
    print("  --> Allowed: Admin deleted user account.")

    # -------------------------------------------------------------------------
    # PART 6: INITIAL SETUP WIZARD LOCKOUT CHECK
    # -------------------------------------------------------------------------
    print("\n[PART 6] Testing First-Time Admin Setup Wizard Lockout...")
    client.get("/logout")
    res_setup = client.get("/setup", follow_redirects=False)
    assert res_setup.status_code == 302, "Should redirect away from /setup since admin already exists"
    assert "/login" in res_setup.headers["Location"]
    print("  --> Enforced: /setup endpoint is permanently locked when an administrator exists.")

    print("\n" + "=" * 75)
    print(" [ALL AUTHENTICATION & ROLE-BASED ACCESS CONTROL TESTS PASSED!]")
    print("=" * 75 + "\n")


if __name__ == "__main__":
    test_auth_and_rbac()
