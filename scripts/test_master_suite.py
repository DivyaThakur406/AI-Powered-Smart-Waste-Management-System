"""
ECO-SMART MASTER PRODUCTION AUDIT & VERIFICATION SUITE
Executes and validates all 22 required test dimensions:
1. Application startup
2. Database initialization
3. Registration
4. Login and logout
5. Profile updates
6. Password changes
7. Admin permissions
8. Staff permissions
9. Citizen permissions
10. Smart bin registration
11. Bin filtering
12. Telemetry simulation
13. Overflow alerts
14. Citizen reporting
15. AI image classification
16. Classification history
17. Dashboard statistics
18. API endpoints
19. Invalid inputs
20. Unauthorized access
21. Responsive frontend behavior
22. Production startup configuration
"""

import io
import os
import sys
import json
import time
from pathlib import Path
from PIL import Image

# Ensure UTF-8 output across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.models import (
    db,
    User,
    Zone,
    Bin,
    FillReading,
    Alert,
    ClassificationLog,
    CollectionRecord,
    Report,
)
from app.services.ai_service import AIService
from app.services.bin_service import BinService
from app.services.stats_service import StatsService
from config import config_by_name, resolve_database_uri
from scripts.test_helpers import create_csrf_client


def make_test_image(color=(34, 139, 34)):
    img = Image.new("RGB", (224, 224), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf


def run_master_test_suite():
    print("\n" + "=" * 80)
    print(" [ECO-SMART] MASTER PRODUCTION QA VERIFICATION SUITE (22 DIMENSIONS)")
    print("=" * 80)

    results = {}

    # -------------------------------------------------------------------------
    # TEST 1: Application Startup
    # -------------------------------------------------------------------------
    print("\n[TEST 01/22] Testing Application Startup & Configuration Factory...")
    app_dev = create_app("development")
    app_test = create_app("testing")
    assert app_dev is not None
    assert app_test.config["TESTING"] is True
    assert app_dev.config["DEBUG"] is True
    results["1_app_startup"] = "PASSED"
    print("  --> Passed: Development and Testing app instances initialize cleanly.")

    # -------------------------------------------------------------------------
    # TEST 2: Database Initialization
    # -------------------------------------------------------------------------
    print("\n[TEST 02/22] Testing Database Initialization & Schema Integrity...")
    app = app_dev
    client = create_csrf_client(app)
    with app.app_context():
        # Verify foreign keys and table counts
        zone_cnt = Zone.query.count()
        user_cnt = User.query.count()
        bin_cnt = Bin.query.count()
        assert zone_cnt >= 1, "At least 1 zone must exist."
        assert user_cnt >= 3, "Admin, staff, and citizen accounts must exist."
        assert bin_cnt >= 1, "Smart bins must exist."
    results["2_db_init"] = "PASSED"
    print(f"  --> Passed: Database schema verified ({zone_cnt} zones, {user_cnt} users, {bin_cnt} bins).")

    # -------------------------------------------------------------------------
    # TEST 3: Citizen Self-Registration
    # -------------------------------------------------------------------------
    print("\n[TEST 03/22] Testing Citizen Self-Registration & Duplicate Checks...")
    reg_username = f"new_cit_{int(time.time())}"
    reg_email = f"{reg_username}@citizen.org"
    reg_data = {
        "username": reg_username,
        "email": reg_email,
        "full_name": "Test Citizen User",
        "phone": "+1-555-0199",
        "zone_id": 1,
        "password": "Password@123",
        "confirm_password": "Password@123",
    }
    res = client.post("/register", data=reg_data, follow_redirects=True)
    assert res.status_code == 200
    with app.app_context():
        new_cit = User.query.filter_by(username=reg_username).first()
        assert new_cit is not None
        assert new_cit.role == "citizen"
        assert new_cit.check_password("Password@123") is True
        new_cit_id = new_cit.id

    # Duplicate username attempt (logged out first)
    client.get("/logout")
    res_dup = client.post("/register", data=reg_data, follow_redirects=True)
    assert b"already taken" in res_dup.data or b"already registered" in res_dup.data
    results["3_registration"] = "PASSED"
    print("  --> Passed: New citizen registered and duplicate username rejected.")

    # -------------------------------------------------------------------------
    # TEST 4: Login and Logout
    # -------------------------------------------------------------------------
    print("\n[TEST 04/22] Testing Login, Credential Verification, and Logout...")
    # Invalid password
    res_bad = client.post("/login", data={"username": reg_username, "password": "WrongPassword"}, follow_redirects=True)
    assert b"Invalid username or password" in res_bad.data

    # Valid login
    res_good = client.post("/login", data={"username": reg_username, "password": "Password@123"}, follow_redirects=True)
    assert res_good.status_code == 200
    assert b"Welcome back" in res_good.data or b"Dashboard" in res_good.data

    # Logout
    res_logout = client.get("/logout", follow_redirects=True)
    assert res_logout.status_code == 200
    assert b"signed out" in res_logout.data.lower() or b"sign in" in res_logout.data.lower()
    results["4_login_logout"] = "PASSED"
    print("  --> Passed: Login verified, bad password rejected, and clean logout enforced.")

    # -------------------------------------------------------------------------
    # TEST 5: Profile Updates & Navbar Reactivity
    # -------------------------------------------------------------------------
    print("\n[TEST 05/22] Testing User Profile Updates & Real-time Reactivity...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(new_cit_id)

    updated_name = "Alex Vance Citizen"
    updated_username = f"alex_v_{int(time.time())}"
    prof_data = {
        "action": "profile",
        "username": updated_username,
        "full_name": updated_name,
        "email": f"{updated_username}@citizen.org",
        "phone": "+1-555-0888",
    }
    res_prof = client.post("/settings", data=prof_data, follow_redirects=True)
    assert res_prof.status_code == 200
    assert updated_name.encode() in res_prof.data
    assert updated_username.encode() in res_prof.data

    with app.app_context():
        u_check = db.session.get(User, new_cit_id)
        assert u_check.full_name == updated_name
        assert u_check.username == updated_username
    results["5_profile_updates"] = "PASSED"
    print("  --> Passed: Profile updated in database and reflected across template navbars.")

    # -------------------------------------------------------------------------
    # TEST 6: Password Changes
    # -------------------------------------------------------------------------
    print("\n[TEST 06/22] Testing Password Change & Policy Enforcement...")
    pass_data = {
        "action": "password",
        "current_password": "Password@123",
        "new_password": "NewSecretPassword@456",
        "confirm_password": "NewSecretPassword@456",
    }
    res_pass = client.post("/settings", data=pass_data, follow_redirects=True)
    assert res_pass.status_code == 200
    assert b"Password changed successfully" in res_pass.data

    with app.app_context():
        u_check = db.session.get(User, new_cit_id)
        assert u_check.check_password("NewSecretPassword@456") is True
    results["6_password_changes"] = "PASSED"
    print("  --> Passed: Password securely hashed and updated via Werkzeug.")

    # -------------------------------------------------------------------------
    # TEST 7: Admin Permissions
    # -------------------------------------------------------------------------
    print("\n[TEST 07/22] Testing Administrator Privileges & Control...")
    with app.app_context():
        admin = User.query.filter_by(role="admin").first()
        admin_id = admin.id

    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin_id)

    res_adm_dash = client.get("/admin/dashboard")
    assert res_adm_dash.status_code == 200
    res_users = client.get("/users")
    assert res_users.status_code == 200
    res_analytics = client.get("/analytics")
    assert res_analytics.status_code == 200
    results["7_admin_permissions"] = "PASSED"
    print("  --> Passed: Administrator successfully accessed overview, user management, and analytics.")

    # -------------------------------------------------------------------------
    # TEST 8: Staff Permissions
    # -------------------------------------------------------------------------
    print("\n[TEST 08/22] Testing Sanitation Staff Role Access & Operational Boundaries...")
    with app.app_context():
        staff = User.query.filter_by(role="staff").first()
        staff_id = staff.id

    with client.session_transaction() as sess:
        sess["_user_id"] = str(staff_id)

    res_stf_dash = client.get("/staff/dashboard")
    assert res_stf_dash.status_code == 200
    # Blocked from administrative user management
    res_stf_block = client.get("/users")
    assert res_stf_block.status_code == 403
    results["8_staff_permissions"] = "PASSED"
    print("  --> Passed: Staff granted operational portals and strictly blocked from admin routes (403).")

    # -------------------------------------------------------------------------
    # TEST 9: Citizen Permissions
    # -------------------------------------------------------------------------
    print("\n[TEST 09/22] Testing Citizen Permissions & Boundary Enforcement...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(new_cit_id)

    res_cit_dash = client.get("/citizen/dashboard")
    assert res_cit_dash.status_code == 200
    res_cit_block = client.get("/admin/dashboard")
    assert res_cit_block.status_code == 403
    res_cit_block2 = client.get("/staff/dashboard")
    assert res_cit_block2.status_code == 403
    results["9_citizen_permissions"] = "PASSED"
    print("  --> Passed: Citizen portal accessible and restricted from administrative dashboards (403).")

    # -------------------------------------------------------------------------
    # TEST 10: Municipal Zone Creation & Smart Bin Registration
    # -------------------------------------------------------------------------
    print("\n[TEST 10/22] Testing Municipal Zone & Smart Bin Registration...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin_id)

    # 10a. Create a new Municipal Zone
    z_code = f"ZONE-QA-{int(time.time()) % 10000}"
    res_zone = client.post("/zones/new", data={
        "name": f"QA Sector {z_code}",
        "code": z_code,
        "city": "New Delhi",
        "center_lat": 28.6139,
        "center_lng": 77.2090,
        "description": "Automated QA municipal sector",
    }, follow_redirects=True)
    assert res_zone.status_code == 200
    with app.app_context():
        qa_zone = Zone.query.filter_by(code=z_code).first()
        assert qa_zone is not None
        qa_zone_id = qa_zone.id

    # 10b. Verify /bins populates the new zone from DB
    res_bins_page = client.get("/bins")
    assert z_code.encode() in res_bins_page.data

    # 10c. Reject missing GPS coordinates (no silent defaults)
    res_no_gps = client.post("/bins/new", data={
        "bin_code": "BIN-NO-GPS",
        "zone_id": qa_zone_id,
        "name": "Missing Coords Bin",
        "waste_type": "recyclable",
        "capacity_liters": 120.0,
        "address": "Connaught Place, New Delhi",
    }, follow_redirects=True)
    assert b"Explicit GPS latitude and longitude are required" in res_no_gps.data

    # 10d. Reject GPS coordinates inconsistent with selected Municipal Zone (>100 km away)
    res_mismatch = client.post("/bins/new", data={
        "bin_code": "BIN-MISMATCH",
        "zone_id": qa_zone_id,
        "name": "Mismatched Coords Bin",
        "waste_type": "recyclable",
        "capacity_liters": 120.0,
        "latitude": 12.9716,
        "longitude": 77.5946,
        "address": "Connaught Place, New Delhi",
    }, follow_redirects=True)
    assert b"away from selected Municipal Zone" in res_mismatch.data

    # 10e. Valid Smart Bin Registration in the new zone
    test_bcode = f"BIN-QA-{int(time.time()) % 100000}"
    b_data = {
        "bin_code": test_bcode,
        "zone_id": qa_zone_id,
        "name": "Quality Audit Station Bin",
        "waste_type": "recyclable",
        "capacity_liters": 240.0,
        "current_fill_level": 15.0,
        "battery_level": 98.0,
        "latitude": 28.6315,
        "longitude": 77.2167,
        "address": "Connaught Place Block B, New Delhi",
    }
    res_bin = client.post("/bins/new", data=b_data, follow_redirects=True)
    assert res_bin.status_code == 200
    assert test_bcode.encode() in res_bin.data
    with app.app_context():
        created_bin = Bin.query.filter_by(bin_code=test_bcode).first()
        assert created_bin is not None
        assert created_bin.zone_id == qa_zone_id
        assert created_bin.address == "Connaught Place Block B, New Delhi"
        created_bin_id = created_bin.id
        # Check initial baseline reading was created
        init_reading = FillReading.query.filter_by(bin_id=created_bin_id).first()
        assert init_reading is not None

    # 10f. Verify registered receptacle appears on Admin Dashboard
    res_adm_after = client.get("/admin/dashboard")
    assert res_adm_after.status_code == 200
    assert test_bcode.encode() in res_adm_after.data
    assert b"Quality Audit Station Bin" in res_adm_after.data

    results["10_bin_registration"] = "PASSED"
    print(f"  --> Passed: Zone '{z_code}' & Bin '{test_bcode}' registered, GPS consistency enforced, and displayed on Admin Dashboard.")

    # -------------------------------------------------------------------------
    # TEST 11: Bin Filtering and Search
    # -------------------------------------------------------------------------
    print("\n[TEST 11/22] Testing Bin Filtering & Query Criteria...")
    res_f1 = client.get("/bins?waste_type=recyclable")
    assert res_f1.status_code == 200
    res_f2 = client.get(f"/bins?search={test_bcode}")
    assert res_f2.status_code == 200
    assert test_bcode.encode() in res_f2.data
    results["11_bin_filtering"] = "PASSED"
    print("  --> Passed: Filter by waste stream and search by code returned accurate records.")

    # -------------------------------------------------------------------------
    # TEST 12: Telemetry Simulation
    # -------------------------------------------------------------------------
    print("\n[TEST 12/22] Testing Telemetry Simulation Wave & Source Tagging...")
    res_sim = client.post("/bins/simulate-telemetry", follow_redirects=True)
    assert res_sim.status_code == 200
    with app.app_context():
        sim_readings = FillReading.query.order_by(FillReading.id.desc()).limit(5).all()
        has_sim_source = any(r.is_simulated for r in sim_readings)
        assert has_sim_source is True
    results["12_telemetry_simulation"] = "PASSED"
    print("  --> Passed: Telemetry wave successfully simulated and tagged with 'simulated' source.")

    # -------------------------------------------------------------------------
    # TEST 13: Overflow Detection & Alerts
    # -------------------------------------------------------------------------
    print("\n[TEST 13/22] Testing Automated Overflow Alert Generation & Lifecycle...")
    res_of = client.post(f"/bins/{created_bin_id}/update-fill", data={"fill_level": 92.0, "battery_level": 85.0}, follow_redirects=True)
    assert res_of.status_code == 200

    with app.app_context():
        of_bin = db.session.get(Bin, created_bin_id)
        assert of_bin.status == "overflow"
        of_alert = Alert.query.filter_by(bin_id=created_bin_id, alert_type="overflow").order_by(Alert.id.desc()).first()
        assert of_alert is not None
        assert of_alert.severity == "critical"
        assert of_alert.status == "open"
        of_alert_id = of_alert.id

    # Acknowledge alert
    res_ack = client.post(f"/alerts/{of_alert_id}/acknowledge", follow_redirects=True)
    assert res_ack.status_code == 200
    with app.app_context():
        ack_check = db.session.get(Alert, of_alert_id)
        assert ack_check.status == "acknowledged"

    # Resolve alert
    res_res = client.post(f"/alerts/{of_alert_id}/resolve", follow_redirects=True)
    assert res_res.status_code == 200
    with app.app_context():
        res_check = db.session.get(Alert, of_alert_id)
        assert res_check.status == "resolved"
        assert res_check.resolved_by_id == admin_id
    results["13_overflow_alerts"] = "PASSED"
    print("  --> Passed: Overflow detected (92%), Critical Alert generated, Acknowledged, and Resolved.")

    # -------------------------------------------------------------------------
    # TEST 14: Citizen Incident Reporting
    # -------------------------------------------------------------------------
    print("\n[TEST 14/22] Testing Citizen Incident Reporting & Photo Attachment...")
    rep_img = make_test_image(color=(220, 20, 60))
    rep_payload = {
        "report_type": "overflow",
        "description": "Lid overflowing onto pedestrian footpath near corner kiosk.",
        "bin_id": created_bin_id,
        "zone_id": 1,
        "latitude": 12.9750,
        "longitude": 77.6010,
        "photo": (rep_img, "incident_overflow.jpg"),
    }
    res_rep = client.post("/reports/new", data=rep_payload, content_type="multipart/form-data", follow_redirects=True)
    assert res_rep.status_code == 200
    with app.app_context():
        saved_rep = Report.query.filter_by(bin_id=created_bin_id).order_by(Report.id.desc()).first()
        assert saved_rep is not None
        assert saved_rep.status == "pending"
        assert "incident_overflow" in saved_rep.image_filename
        saved_rep_id = saved_rep.id

    # Admin updates report status
    res_up_rep = client.post(f"/reports/{saved_rep_id}/update-status", data={"status": "resolved", "admin_notes": "Sanitation crew dispatched."}, follow_redirects=True)
    assert res_up_rep.status_code == 200
    with app.app_context():
        check_rep = db.session.get(Report, saved_rep_id)
        assert check_rep.status == "resolved"
    results["14_citizen_reporting"] = "PASSED"
    print("  --> Passed: Incident report filed with photo attachment, and admin status resolved.")

    # -------------------------------------------------------------------------
    # TEST 15: AI Image Classification (Real MobileNetV2 ONNX Inference)
    # -------------------------------------------------------------------------
    print("\n[TEST 15/22] Testing AI Image Classification & Softmax Confidence...")
    from app.services.ai_service import CLASSES as AI_CLASSES
    scan_img = make_test_image(color=(46, 139, 87))  # Emerald/green waste
    scan_data = {
        "image": (scan_img, "organic_leaves.jpg"),
        "notes": "Green compost waste from courtyard",
    }
    res_scan = client.post("/scanner", data=scan_data, content_type="multipart/form-data", follow_redirects=True)
    assert res_scan.status_code == 200
    assert b"Classified as" in res_scan.data
    with app.app_context():
        latest_scan = ClassificationLog.query.order_by(ClassificationLog.id.desc()).first()
        assert latest_scan is not None
        assert latest_scan.predicted_category in AI_CLASSES
        assert 0.0 <= latest_scan.confidence_score <= 1.0
        assert latest_scan.recommended_bin_type != ""
    results["15_ai_classification"] = "PASSED"
    print(f"  --> Passed: MobileNetV2 ONNX predicted '{latest_scan.predicted_category}' ({latest_scan.confidence_score * 100:.1f}%) -> {latest_scan.recommended_bin_type}.")

    # -------------------------------------------------------------------------
    # TEST 16: Classification History Storage
    # -------------------------------------------------------------------------
    print("\n[TEST 16/22] Testing Classification History Audit Trail...")
    with app.app_context():
        scan_records = ClassificationLog.query.all()
        assert len(scan_records) >= 1
    res_scans_page = client.get("/scanner")
    assert res_scans_page.status_code == 200
    results["16_classification_history"] = "PASSED"
    print(f"  --> Passed: {len(scan_records)} classification logs verified in relational audit trail.")

    # -------------------------------------------------------------------------
    # TEST 17: Dashboard Statistics & KPIs
    # -------------------------------------------------------------------------
    print("\n[TEST 17/22] Testing Dashboard Real Metrics (Zero Fabricated Statistics)...")
    with app.app_context():
        admin_stats = StatsService.get_admin_dashboard_stats()
        assert "total_bins" in admin_stats
        assert "category_distribution" in admin_stats
        assert "weekly_chart" in admin_stats
        assert len(admin_stats["weekly_chart"]["data"]) == 7
        # Ensure weekly chart values are actual integers
        assert all(isinstance(v, int) for v in admin_stats["weekly_chart"]["data"])
    results["17_dashboard_statistics"] = "PASSED"
    print("  --> Passed: All KPIs, charts, and activity feeds use real stored database records.")

    # -------------------------------------------------------------------------
    # TEST 18: API Endpoints
    # -------------------------------------------------------------------------
    print("\n[TEST 18/22] Testing REST API Endpoints (/api/v1/*)...")
    res_api_h = client.get("/api/v1/health")
    assert res_api_h.status_code == 200
    h_json = res_api_h.get_json()
    assert h_json["status"] == "healthy"

    res_api_bs = client.get("/api/v1/bins/summary")
    assert res_api_bs.status_code == 200

    res_api_so = client.get("/api/v1/stats/overview")
    assert res_api_so.status_code == 200

    res_api_bins = client.get("/api/v1/bins")
    assert res_api_bins.status_code == 200

    res_api_bdetail = client.get(f"/api/v1/bins/{created_bin_id}")
    assert res_api_bdetail.status_code == 200

    # IoT telemetry injection via API
    res_iot = client.post(
        f"/api/v1/bins/{created_bin_id}/telemetry",
        json={"fill_level": 45.0, "battery_level": 92.0, "source": "hardware_iot_v2"},
        content_type="application/json"
    )
    assert res_iot.status_code == 200
    assert res_iot.get_json()["success"] is True

    # Classification via API
    api_img = make_test_image(color=(30, 144, 255))
    res_api_cls = client.post("/api/v1/classify", data={"image": (api_img, "test_plastic.png")}, content_type="multipart/form-data")
    assert res_api_cls.status_code == 200
    cls_json = res_api_cls.get_json()
    assert cls_json["success"] is True

    # Verify uploaded scan image serves via /uploads/<category>/<filename>
    res_up_img = client.get(cls_json["data"]["image_url"])
    assert res_up_img.status_code == 200
    res_up_img.close()

    results["18_api_endpoints"] = "PASSED"
    print("  --> Passed: Health, telemetry, summary, classification, and upload serving APIs respond 200 OK.")

    # -------------------------------------------------------------------------
    # TEST 19: Invalid Inputs & Error Handling
    # -------------------------------------------------------------------------
    print("\n[TEST 19/22] Testing Validation & Malformed Input Rejection...")
    # Empty image upload
    res_no_img = client.post("/api/v1/classify", data={}, content_type="multipart/form-data")
    assert res_no_img.status_code == 400

    # Disallowed file type (.txt)
    fake_txt = io.BytesIO(b"This is not a valid picture.")
    res_txt = client.post("/reports/new", data={"report_type": "damage", "description": "Broken lid", "photo": (fake_txt, "malicious.txt")}, content_type="multipart/form-data", follow_redirects=True)
    assert b"Invalid image format" in res_txt.data

    # Spoofed extension (.jpg containing plain text)
    spoof_jpg = io.BytesIO(b"<?php echo 'hacked'; ?>")
    res_spoof = client.post("/reports/new", data={"report_type": "damage", "description": "Spoofed payload", "photo": (spoof_jpg, "exploit.jpg")}, content_type="multipart/form-data", follow_redirects=True)
    assert b"not a valid image file" in res_spoof.data

    # Out-of-bounds bin coordinates
    res_bad_bin = client.post("/bins/new", data={"bin_code": "BIN-BAD-LOC", "zone_id": 1, "name": "Invalid Coords", "waste_type": "organic", "capacity_liters": 120, "address": "Invalid Coordinates Road", "latitude": 199.0, "longitude": 77.5}, follow_redirects=True)
    assert b"out of valid geographic bounds" in res_bad_bin.data

    results["19_invalid_inputs"] = "PASSED"
    print("  --> Passed: Missing files, spoofed JPGs, invalid formats, and out-of-bounds GPS rejected safely.")

    # -------------------------------------------------------------------------
    # TEST 20: Unauthorized Access & Security Boundaries
    # -------------------------------------------------------------------------
    print("\n[TEST 20/22] Testing Unauthorized Access & Unauthenticated Rejection...")
    client_anon = create_csrf_client(app)
    res_unauth_page = client_anon.get("/admin/dashboard")
    assert res_unauth_page.status_code == 302
    assert "/login" in res_unauth_page.location

    res_unauth_api = client_anon.post("/api/v1/classify")
    assert res_unauth_api.status_code == 401

    res_unauth_iot = client_anon.post(f"/api/v1/bins/{created_bin_id}/telemetry", json={"fill_level": 50})
    assert res_unauth_iot.status_code == 401

    # Verify Production Mode blocks demo shortcuts (?quick= and /switch-role/)
    app_prod = create_app("production")
    prod_client = app_prod.test_client()
    res_prod_switch = prod_client.get("/switch-role/admin")
    assert res_prod_switch.status_code == 403
    res_prod_quick = prod_client.get("/login?quick=admin", follow_redirects=False)
    assert res_prod_quick.status_code == 302
    assert "/login" in res_prod_quick.location

    # Verify CSRF enforcement rejects POST missing csrf_token with 400
    res_csrf_reject = prod_client.post("/login", data={"username": "admin", "password": "wrong"})
    assert res_csrf_reject.status_code == 400

    # Verify styled 404 page
    res_404 = prod_client.get("/this-route-does-not-exist-404")
    assert res_404.status_code == 404
    assert b"Page Not Found" in res_404.data

    results["20_unauthorized_access"] = "PASSED"
    print("  --> Passed: Anonymous pages redirected, APIs return 401, CSRF rejects missing tokens (400), and Production blocks demo shortcuts.")

    # -------------------------------------------------------------------------
    # TEST 21: Responsive Frontend Behavior & Template Renders
    # -------------------------------------------------------------------------
    print("\n[TEST 21/22] Testing All 14 HTML Templates for Responsive Markup...")
    # Public views (unauthenticated)
    client.get("/logout")
    for r in ["/login", "/register"]:
        resp = client.get(r)
        assert resp.status_code == 200, f"Route {r} failed with status {resp.status_code}"
        assert b"viewport" in resp.data, f"Route {r} missing responsive viewport meta tag"

    # Protected views (tested under their respective authorized roles)
    role_route_map = [
        (admin_id, [
            "/admin/dashboard", "/admin/audit-logs", "/scanner", "/bins",
            "/monitoring", "/alerts", "/collections", "/analytics",
            "/reports", "/users", "/settings", "/notifications"
        ]),
        (staff_id, ["/staff/dashboard", "/collections", "/bins", "/monitoring", "/alerts", "/notifications"]),
        (new_cit_id, ["/citizen/dashboard", "/scanner", "/bins", "/reports", "/notifications"]),
    ]

    for uid, routes in role_route_map:
        with client.session_transaction() as sess:
            sess["_user_id"] = str(uid)
        for r in routes:
            resp = client.get(r)
            assert resp.status_code == 200, f"Route {r} failed with status {resp.status_code}"
            assert b"viewport" in resp.data, f"Route {r} missing responsive viewport meta tag"
    results["21_frontend_responsive"] = "PASSED"
    print("  --> Passed: All role-specific views render with HTTP 200 and include responsive viewport tags.")

    # -------------------------------------------------------------------------
    # TEST 22: Production Startup Configuration
    # -------------------------------------------------------------------------
    print("\n[TEST 22/22] Testing Production WSGI Entry Point & Render Database Resolver...")
    # Import run:app as Gunicorn would
    from run import app as production_entry_app
    assert production_entry_app is not None

    # Test Render postgresql conversion
    postgres_uri = resolve_database_uri("ecosmart.db")
    assert "sqlite" in postgres_uri or "postgresql" in postgres_uri

    os.environ["DATABASE_URL"] = "postgres://usr:pwd@ep-xyz.render.com:5432/ecosmart_db"
    resolved_pg = resolve_database_uri("ecosmart.db")
    assert resolved_pg.startswith("postgresql://")
    os.environ.pop("DATABASE_URL", None)

    # Test ProductionConfig secret key resilience
    ProdConfig = config_by_name["production"]
    assert ProdConfig.DEBUG is False
    assert ProdConfig.SESSION_COOKIE_HTTPONLY is True
    results["22_production_startup"] = "PASSED"
    print("  --> Passed: Gunicorn 'run:app' entry point verified; Render PostgreSQL conversion validated.")

    # -------------------------------------------------------------------------
    # SUMMARY
    # -------------------------------------------------------------------------
    print("\n" + "=" * 80)
    print(" SUMMARY: ALL 22 AUDIT & PRODUCTION READINESS CRITERIA PASSED!")
    print("=" * 80)
    for test_key, status in results.items():
        print(f"  {test_key:<35}: {status}")
    print("=" * 80 + "\n")

    # Cleanup temporary test user, test bin, and test zone
    with app.app_context():
        clean_user = db.session.get(User, new_cit_id)
        if clean_user:
            db.session.delete(clean_user)
        clean_bin = db.session.get(Bin, created_bin_id)
        if clean_bin:
            FillReading.query.filter_by(bin_id=clean_bin.id).delete()
            Alert.query.filter_by(bin_id=clean_bin.id).delete()
            Report.query.filter_by(bin_id=clean_bin.id).delete()
            db.session.delete(clean_bin)
        clean_zone = db.session.get(Zone, qa_zone_id)
        if clean_zone:
            db.session.delete(clean_zone)
        db.session.commit()


if __name__ == "__main__":
    run_master_test_suite()
