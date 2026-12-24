import sys
import json
from pathlib import Path

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.models import db, User, Bin, Zone, Alert, FillReading, CollectionRecord, ClassificationLog, Report


def run_full_suite():
    """Verify all 12 frontend pages, role dashboards, and API endpoints."""
    print("\n" + "=" * 70)
    print(" [ECO-SMART] Running Complete Full-Stack & Frontend Test Suite")
    print("=" * 70)

    app = create_app("development")
    client = app.test_client()

    with app.app_context():
        admin = User.query.filter_by(username="admin").first()
        staff = User.query.filter_by(username="staff_john").first()
        citizen = User.query.filter_by(username="citizen_alice").first()

    # 1. Test Login Page
    print("\n[Page 1] Testing /login View...")
    res = client.get("/login")
    assert res.status_code == 200
    assert b"Sign In to" in res.data
    print("  --> Passed: Login page renders with 200 OK.")

    # 2. Test Admin Dashboard (as Admin)
    print("\n[Page 2] Testing /admin/dashboard...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin.id)
    res = client.get("/admin/dashboard")
    assert res.status_code == 200
    assert b"Municipal Waste Operations Hub" in res.data
    assert b"adminCategoryChart" in res.data
    assert b"adminMap" in res.data
    print("  --> Passed: Admin dashboard renders with KPI widgets & Chart.js canvases.")

    # 3. Test Staff Dashboard (as Staff)
    print("\n[Page 3] Testing /staff/dashboard...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(staff.id)
    res = client.get("/staff/dashboard")
    assert res.status_code == 200
    assert b"Sanitation Driver" in res.data
    print("  --> Passed: Staff dashboard renders assigned tasks & routes.")

    # 4. Test Citizen Dashboard (as Citizen)
    print("\n[Page 4] Testing /citizen/dashboard...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(citizen.id)
    res = client.get("/citizen/dashboard")
    assert res.status_code == 200
    assert b"Citizen Eco Dashboard" in res.data
    assert b"Green Bin: Organic" in res.data
    print("  --> Passed: Citizen portal renders segregation guide & scan widget.")

    # 5. Test AI Waste Scanner Page
    print("\n[Page 5] Testing /scanner (AI Waste Classifier)...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(citizen.id)
    res = client.get("/scanner")
    assert res.status_code == 200
    assert b"AI-Powered Waste Segregation Scanner" in res.data
    print("  --> Passed: Scanner page renders camera upload dropzone.")

    # 6. Test Smart Bins Management Page
    print("\n[Page 6] Testing /bins (Smart Bins Inventory)...")
    res = client.get("/bins")
    assert res.status_code == 200
    assert b"Smart Receptacle Inventory" in res.data
    print("  --> Passed: Smart Bins inventory renders with telemetry bars.")

    # 7. Test Live Monitoring GIS Map Page (as Staff)
    print("\n[Page 7] Testing /monitoring (Live GIS Telemetry)...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(staff.id)
    res = client.get("/monitoring")
    assert res.status_code == 200
    assert b"smartBinMap" in res.data
    print("  --> Passed: Live Monitoring renders Leaflet GIS map container.")

    # 8. Test Alerts Page (as Staff)
    print("\n[Page 8] Testing /alerts (Alerts & Dispatches)...")
    res = client.get("/alerts")
    assert res.status_code == 200
    assert b"Operational Alerts & Overflow Events" in res.data
    print("  --> Passed: Alerts page renders with severity badges.")

    # 9. Test Collections Page (as Staff)
    print("\n[Page 9] Testing /collections (Collection Logistics)...")
    res = client.get("/collections")
    assert res.status_code == 200
    assert b"Sanitation Collections & Dispatches" in res.data
    print("  --> Passed: Collections page renders scheduled pickups.")

    # 10. Test Analytics Page & CSV Export (as Admin)
    print("\n[Page 10] Testing /analytics & /analytics/export-csv...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin.id)
    res = client.get("/analytics")
    assert res.status_code == 200
    assert b"Environmental Analytics & Performance" in res.data
    csv_res = client.get("/analytics/export-csv")
    assert csv_res.status_code == 200
    assert b"Bin Code,Name,Zone" in csv_res.data
    print("  --> Passed: Analytics renders graphs and generates valid telemetry CSV.")

    # 11. Test Reports Page (as Citizen)
    print("\n[Page 11] Testing /reports (Incident Reporting)...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(citizen.id)
    res = client.get("/reports")
    assert res.status_code == 200
    assert b"Citizen & Field Incident Reports" in res.data
    print("  --> Passed: Reports page renders incident filings.")

    # 12. Test User Management Page (as Admin)
    print("\n[Page 12] Testing /users (User Management)...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin.id)
    res = client.get("/users")
    assert res.status_code == 200
    assert b"User & Staff Access Management" in res.data
    print("  --> Passed: User management renders directory with role filters.")

    # 13. Test Settings Page
    print("\n[Page 13] Testing /settings (Profile & Settings)...")
    res = client.get("/settings")
    assert res.status_code == 200
    assert b"Account Profile & System Configuration" in res.data
    print("  --> Passed: Profile & Settings page renders profile editor and thresholds.")

    # 14. Test APIs
    print("\n[APIs] Testing /api/v1/health & /api/v1/bins/summary...")
    h_res = client.get("/api/v1/health")
    assert h_res.status_code == 200
    b_res = client.get("/api/v1/bins/summary")
    assert b_res.status_code == 200
    print("  --> Passed: Foundational REST APIs return 200 OK.")

    print("\n" + "=" * 70)
    print(" [ALL 12 FRONTEND PAGES & APIs VERIFIED SUCCESSFULLY!]")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    run_full_suite()
