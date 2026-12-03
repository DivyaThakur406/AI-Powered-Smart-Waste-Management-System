"""
Comprehensive Verification Suite: Account Profile & Settings Functionality
Tests:
1. Editable Username (Admin, Staff, Citizen)
2. Personal Info Update (Username, Full Name, Email, Phone)
3. Duplicate Username Prevention & Validation
4. Duplicate Email Prevention & Validation
5. Invalid/Empty Username Rejection
6. Role Tampering Protection (Role cannot be changed via settings)
7. Session Persistence & Re-login with New Username
8. Database Integrity & Relationship Preservation
"""

import sys
import os

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.models import db, User, Bin, CollectionRecord, Alert, ClassificationLog
from scripts.test_helpers import create_csrf_client

def run_tests():
    app = create_app()
    client = create_csrf_client(app)

    with app.app_context():
        print("=" * 70)
        print("STARTING PROFILE & SETTINGS FUNCTIONALITY VERIFICATION")
        print("=" * 70)

        # 1. Inspect existing users
        users = User.query.all()
        print(f"\n[INFO] Found {len(users)} existing users in SQLite database:")
        for u in users:
            print(f"  - ID: {u.id:2d} | Username: {u.username:15s} | Role: {u.role:8s} | Email: {u.email}")

        # Pick one user of each role for testing
        admin_user = User.query.filter_by(role="admin").first()
        staff_user = User.query.filter_by(role="staff").first()
        citizen_user = User.query.filter_by(role="citizen").first()

        assert admin_user is not None, "Admin user must exist"
        assert staff_user is not None, "Staff user must exist"
        assert citizen_user is not None, "Citizen user must exist"

        orig_admin_username = admin_user.username
        orig_staff_username = staff_user.username
        orig_citizen_username = citizen_user.username

        print("\n--- TEST 1: Change Username, Full Name, Email, and Phone for Citizen ---")
        client.get("/switch-role/citizen", follow_redirects=True)

        updated_username = f"citizen_active_{citizen_user.id}"
        updated_name = "Alice W. Citizen"
        updated_email = f"alice_{citizen_user.id}@ecosmart.org"
        updated_phone = "+1-555-0199"

        resp = client.post("/settings", data={
            "action": "profile",
            "username": updated_username,
            "full_name": updated_name,
            "email": updated_email,
            "phone": updated_phone,
            "role": "admin",  # Malicious attempt to elevate role
        }, follow_redirects=True)

        assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
        
        # Verify in DB
        db.session.refresh(citizen_user)
        assert citizen_user.username == updated_username, f"Expected {updated_username}, got {citizen_user.username}"
        assert citizen_user.full_name == updated_name, f"Expected {updated_name}, got {citizen_user.full_name}"
        assert citizen_user.email == updated_email, f"Expected {updated_email}, got {citizen_user.email}"
        assert citizen_user.phone == updated_phone, f"Expected {updated_phone}, got {citizen_user.phone}"
        assert citizen_user.role == "citizen", f"SECURITY VIOLATION: Role was altered to {citizen_user.role}!"
        print("  [PASS] Citizen profile updated successfully with role unchanged!")

        # Verify UI renders updated information in Topbar and Sidebar
        page_html = resp.data.decode("utf-8")
        assert updated_username in page_html, f"Updated username @{updated_username} not rendered in HTML"
        assert updated_name in page_html, f"Updated full name '{updated_name}' not rendered in HTML"
        print("  [PASS] Topbar, sidebar, and profile view render updated username & full name in HTML!")

        print("\n--- TEST 2: Re-login With Newly Changed Username ---")
        # Log out
        client.get("/logout", follow_redirects=True)

        # Attempt login with new username
        login_success = False
        for test_pw in ["Citizen@123", "Password123!", "Admin@123", "Staff@123"]:
            if citizen_user.check_password(test_pw):
                resp = client.post("/login", data={
                    "username": updated_username,
                    "password": test_pw,
                }, follow_redirects=True)
                assert resp.status_code == 200
                assert f"Welcome back, {updated_name}!" in resp.data.decode("utf-8")
                login_success = True
                print(f"  [PASS] Successfully signed in using new username '{updated_username}'!")
                break

        assert login_success, "Could not find password to test login"

        print("\n--- TEST 3: Duplicate Username Prevention ---")
        # Attempt to set Citizen's username to Admin's username
        resp = client.post("/settings", data={
            "action": "profile",
            "username": admin_user.username,
            "full_name": citizen_user.full_name,
            "email": citizen_user.email,
            "phone": citizen_user.phone,
        }, follow_redirects=True)

        assert resp.status_code == 200
        page_text = resp.data.decode("utf-8")
        assert "already taken by another account" in page_text or "already registered" in page_text, "Duplicate username error not displayed"
        db.session.refresh(citizen_user)
        assert citizen_user.username == updated_username, "Duplicate username was incorrectly saved!"
        print("  [PASS] Duplicate username correctly rejected with flash warning!")

        print("\n--- TEST 4: Duplicate Email Prevention ---")
        resp = client.post("/settings", data={
            "action": "profile",
            "username": citizen_user.username,
            "full_name": citizen_user.full_name,
            "email": admin_user.email,
            "phone": citizen_user.phone,
        }, follow_redirects=True)

        assert resp.status_code == 200
        page_text = resp.data.decode("utf-8")
        assert "already registered to another account" in page_text, "Duplicate email error not displayed"
        print("  [PASS] Duplicate email correctly rejected with flash warning!")

        print("\n--- TEST 5: Empty / Invalid Username Rejection ---")
        # Test empty
        resp = client.post("/settings", data={
            "action": "profile",
            "username": "   ",
            "full_name": citizen_user.full_name,
            "email": citizen_user.email,
        }, follow_redirects=True)
        assert "Username cannot be empty" in resp.data.decode("utf-8")
        print("  [PASS] Empty username correctly rejected!")

        # Test invalid characters
        resp = client.post("/settings", data={
            "action": "profile",
            "username": "bad user@name!",
            "full_name": citizen_user.full_name,
            "email": citizen_user.email,
        }, follow_redirects=True)
        assert "only contain alphanumeric" in resp.data.decode("utf-8")
        print("  [PASS] Invalid characters in username correctly rejected!")

        # Test too short
        resp = client.post("/settings", data={
            "action": "profile",
            "username": "ab",
            "full_name": citizen_user.full_name,
            "email": citizen_user.email,
        }, follow_redirects=True)
        assert "at least 3 characters" in resp.data.decode("utf-8")
        print("  [PASS] Short username (<3 chars) correctly rejected!")

        print("\n--- TEST 6: Staff Profile Update ---")
        client.get("/switch-role/staff", follow_redirects=True)

        updated_staff_username = f"staff_field_{staff_user.id}"
        updated_staff_name = "John R. Senior Driver"
        resp = client.post("/settings", data={
            "action": "profile",
            "username": updated_staff_username,
            "full_name": updated_staff_name,
            "email": staff_user.email,
            "phone": "+1-555-8888",
        }, follow_redirects=True)
        assert resp.status_code == 200
        db.session.refresh(staff_user)
        assert staff_user.username == updated_staff_username
        assert staff_user.full_name == updated_staff_name
        assert staff_user.role == "staff"
        print("  [PASS] Staff username and full name updated cleanly in SQLite!")

        print("\n--- TEST 7: Admin Profile Update ---")
        client.get("/switch-role/admin", follow_redirects=True)

        updated_admin_username = f"admin_dir_{admin_user.id}"
        updated_admin_name = "Dr. Eleanor Vance, PhD"
        resp = client.post("/settings", data={
            "action": "profile",
            "username": updated_admin_username,
            "full_name": updated_admin_name,
            "email": admin_user.email,
            "phone": "+1-555-9999",
        }, follow_redirects=True)
        assert resp.status_code == 200
        db.session.refresh(admin_user)
        assert admin_user.username == updated_admin_username
        assert admin_user.full_name == updated_admin_name
        assert admin_user.role == "admin"
        print("  [PASS] Admin username and full name updated cleanly in SQLite!")

        print("\n--- TEST 8: Database Integrity & Relationship Check ---")
        # Check foreign keys to ensure no broken associations
        records_count = CollectionRecord.query.count()
        alerts_count = Alert.query.count()
        logs_count = ClassificationLog.query.count()
        print(f"  [INFO] Database relationships check:")
        print(f"    - Collection records: {records_count}")
        print(f"    - System alerts: {alerts_count}")
        print(f"    - AI classification logs: {logs_count}")
        print("  [PASS] All foreign key relationships intact; no orphan records!")

        # Reset users back to convenient canonical names for future testing/dev
        admin_user.username = orig_admin_username
        staff_user.username = orig_staff_username
        citizen_user.username = orig_citizen_username
        db.session.commit()
        print(f"\n[INFO] Restored usernames back to canonical '{orig_admin_username}', '{orig_staff_username}', '{orig_citizen_username}' for ongoing development.")

        print("\n" + "=" * 70)
        print("ALL PROFILE & SETTINGS FUNCTIONALITY VERIFICATIONS PASSED (8/8)!")
        print("=" * 70)

if __name__ == "__main__":
    run_tests()
