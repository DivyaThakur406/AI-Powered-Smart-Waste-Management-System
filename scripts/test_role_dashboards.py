import io
import json
import sys
from pathlib import Path
from PIL import Image

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.models import db, User, Zone, PickupRequest, Notification, AuditLog
from scripts.test_helpers import create_csrf_client


def make_test_png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(16, 185, 129)).save(buf, format="PNG")
    buf.seek(0)
    return buf


def run_role_dashboard_tests():
    print("\n" + "=" * 78)
    print(" [ECO-SMART] THREE INDEPENDENT ROLE DASHBOARDS & RBAC E2E TEST SUITE")
    print("=" * 78)

    app = create_app("development")
    client = create_csrf_client(app)

    with app.app_context():
        admin = User.query.filter_by(username="admin").first()
        staff = User.query.filter_by(username="staff_john").first()
        citizen = User.query.filter_by(username="citizen_alice").first()
        zone = Zone.query.first()
        assert admin and staff and citizen, "Seeded admin, staff_john, and citizen_alice accounts must exist!"

    # -------------------------------------------------------------------------
    # 1. Separate Login Options & Cross-Portal Rejection + Public Landing Page
    # -------------------------------------------------------------------------
    print("\n[1] Testing Public Landing Page & Separate Admin, Citizen, and Staff Login Portals...")
    landing_res = client.get("/")
    assert landing_res.status_code == 200
    assert b"Transforming Waste Management Through Artificial Intelligence" in landing_res.data
    assert b"Get Started" in landing_res.data and b"Explore Platform" in landing_res.data

    login_page = client.get("/login")
    assert login_page.status_code == 200
    assert b"Citizen Login" in login_page.data
    assert b"Staff Login" in login_page.data
    assert b"Admin Login" in login_page.data

    # Citizen trying to sign in via Admin portal must be rejected
    bad_portal = client.post("/login", data={
        "portal_role": "admin",
        "username": "citizen_alice",
        "password": "Citizen@123",
    }, follow_redirects=True)
    assert b"Access denied for Admin login" in bad_portal.data

    # Citizen signs in via Citizen portal -> redirected to /citizen/dashboard
    cit_login = client.post("/login", data={
        "portal_role": "citizen",
        "username": "citizen_alice",
        "password": "Citizen@123",
    }, follow_redirects=False)
    assert cit_login.status_code == 302
    assert "/citizen/dashboard" in cit_login.headers["Location"]
    client.get("/logout")

    # Staff signs in via Staff portal -> redirected to /staff/dashboard
    stf_login = client.post("/login", data={
        "portal_role": "staff",
        "username": "staff_john",
        "password": "Staff@123",
    }, follow_redirects=False)
    assert stf_login.status_code == 302
    assert "/staff/dashboard" in stf_login.headers["Location"]
    client.get("/logout")

    # Admin signs in via Admin portal -> redirected to /admin/dashboard
    adm_login = client.post("/login", data={
        "portal_role": "admin",
        "username": "admin",
        "password": "Admin@123",
    }, follow_redirects=False)
    assert adm_login.status_code == 302
    assert "/admin/dashboard" in adm_login.headers["Location"]
    # 1b. Sequential Session Isolation Test: Admin -> Logout -> Citizen -> Logout -> Staff
    s1 = client.post("/login", data={"portal_role": "admin", "username": "admin", "password": "Admin@123", "remember": "on"}, follow_redirects=True)
    assert s1.status_code == 200 and b"Municipal Waste Operations Hub" in s1.data
    with client.session_transaction() as sess:
        assert sess.get("user_role") == "admin"
    client.get("/logout")

    s2 = client.post("/login", data={"portal_role": "citizen", "username": "citizen_alice", "password": "Citizen@123"}, follow_redirects=True)
    assert s2.status_code == 200 and b"Citizen Eco Dashboard" in s2.data and b"Municipal Waste Operations Hub" not in s2.data
    with client.session_transaction() as sess:
        assert sess.get("user_role") == "citizen"
    client.get("/logout")

    s3 = client.post("/login", data={"portal_role": "staff", "username": "staff_john", "password": "Staff@123"}, follow_redirects=True)
    assert s3.status_code == 200 and b"Sanitation Driver" in s3.data and b"Municipal Waste Operations Hub" not in s3.data
    with client.session_transaction() as sess:
        assert sess.get("user_role") == "staff"
    client.get("/logout")
    print("  --> Passed: Each role authenticates via its portal, clears stale sessions, and opens its own dashboard.")

    # -------------------------------------------------------------------------
    # 2. Strict Cross-Role Isolation (HTML + APIs + Separate Navigation)
    # -------------------------------------------------------------------------
    print("\n[2] Testing Cross-Role Access Prevention & Separate Navigation Menus...")

    # Admin isolation: can access Admin, blocked from Staff & Citizen portals
    client.post("/login", data={"portal_role": "admin", "username": "admin", "password": "Admin@123"})
    assert client.get("/admin/dashboard").status_code == 200
    assert b"Admin Command OS" in client.get("/admin/dashboard").data
    assert client.get("/staff/dashboard").status_code == 403
    assert client.get("/citizen/dashboard").status_code == 403
    assert client.get("/api/v1/admin/overview").status_code == 200
    assert client.get("/api/v1/staff/tasks").status_code == 403
    assert client.get("/api/v1/citizen/dashboard").status_code == 403
    client.get("/logout")

    # Citizen isolation: Citizen top-nav, blocked from Admin, Staff, Monitoring, Alerts, Collections, Analytics
    client.post("/login", data={"portal_role": "citizen", "username": "citizen_alice", "password": "Citizen@123"})
    cit_html = client.get("/citizen/dashboard")
    assert cit_html.status_code == 200
    assert b"Citizen Eco Portal" in cit_html.data
    assert b"Schedule Waste Collection" in cit_html.data
    assert b"Admin Command OS" not in cit_html.data
    for forbidden in ["/admin/dashboard", "/staff/dashboard", "/monitoring", "/alerts", "/collections", "/analytics", "/users", "/admin/audit-logs"]:
        assert client.get(forbidden).status_code == 403, f"Citizen should be 403 on {forbidden}"
    assert client.get("/api/v1/citizen/dashboard").status_code == 200
    assert client.get("/api/v1/admin/overview").status_code == 403
    assert client.get("/api/v1/staff/tasks").status_code == 403
    client.get("/logout")

    # Staff isolation: Staff mobile-dock layout, blocked from Admin, Citizen, Users, Analytics
    client.post("/login", data={"portal_role": "staff", "username": "staff_john", "password": "Staff@123"})
    stf_html = client.get("/staff/dashboard")
    assert stf_html.status_code == 200
    assert b"Field Operations Console" in stf_html.data
    assert b"staff-mobile-dock" in stf_html.data
    for forbidden in ["/admin/dashboard", "/citizen/dashboard", "/analytics", "/users", "/admin/audit-logs"]:
        assert client.get(forbidden).status_code == 403, f"Staff should be 403 on {forbidden}"
    assert client.get("/api/v1/staff/tasks").status_code == 200
    assert client.get("/api/v1/admin/overview").status_code == 403
    assert client.get("/api/v1/citizen/dashboard").status_code == 403
    client.get("/logout")
    print("  --> Passed: All 3 dashboards have separate layouts/nav and strictly enforce 403 cross-role blocks.")

    # -------------------------------------------------------------------------
    # 3. End-to-End Multi-Role Pickup Workflow (Citizen -> Admin -> Staff)
    # -------------------------------------------------------------------------
    print("\n[3] Testing End-to-End Citizen Pickup -> Admin Assignment -> Staff Completion...")
    # Citizen schedules two pickups and cancels one
    client.post("/login", data={"portal_role": "citizen", "username": "citizen_alice", "password": "Citizen@123"})
    r1 = client.post("/citizen/pickups/new", data={
        "waste_category": "recyclable",
        "estimated_weight_kg": "6.5",
        "zone_id": zone.id if zone else "",
        "preferred_date": "2026-12-10T10:30",
        "address": "42 Green Park Avenue",
        "notes": "Two blue recycling bags",
    }, follow_redirects=True)
    assert r1.status_code == 200

    r2 = client.post("/citizen/pickups/new", data={
        "waste_category": "organic",
        "estimated_weight_kg": "3.0",
        "zone_id": zone.id if zone else "",
        "preferred_date": "2026-12-11T09:00",
        "address": "99 Cancel Street",
    }, follow_redirects=True)
    assert r2.status_code == 200

    with app.app_context():
        p_active = PickupRequest.query.filter_by(address="42 Green Park Avenue").order_by(PickupRequest.id.desc()).first()
        p_cancel = PickupRequest.query.filter_by(address="99 Cancel Street").order_by(PickupRequest.id.desc()).first()
        assert p_active is not None and p_cancel is not None
        p_active_id, p_cancel_id = p_active.id, p_cancel.id

    # Citizen cancels second pickup
    res_cancel = client.post(f"/citizen/pickups/{p_cancel_id}/cancel", follow_redirects=True)
    assert res_cancel.status_code == 200
    with app.app_context():
        assert db.session.get(PickupRequest, p_cancel_id).status == "cancelled"
    client.get("/logout")

    # Admin assigns p_active to staff_john
    client.post("/login", data={"portal_role": "admin", "username": "admin", "password": "Admin@123"})
    res_assign = client.post(f"/admin/pickups/{p_active_id}/assign", data={"staff_id": staff.id}, follow_redirects=True)
    assert res_assign.status_code == 200
    with app.app_context():
        assigned_p = db.session.get(PickupRequest, p_active_id)
        assert assigned_p.status == "assigned"
        assert assigned_p.staff_id == staff.id
    client.get("/logout")

    # Staff accepts, starts, and completes with completion photo
    client.post("/login", data={"portal_role": "staff", "username": "staff_john", "password": "Staff@123"})
    assert client.post(f"/staff/pickups/{p_active_id}/accept", follow_redirects=True).status_code == 200
    assert client.post(f"/staff/pickups/{p_active_id}/start", follow_redirects=True).status_code == 200
    with app.app_context():
        p_obj = db.session.get(PickupRequest, p_active_id)
        p_lat = p_obj.latitude if p_obj.latitude is not None else 12.9716
        p_lng = p_obj.longitude if p_obj.longitude is not None else 77.5946
        p_pin = p_obj.completion_pin

    res_comp = client.post(
        f"/staff/pickups/{p_active_id}/complete",
        data={
            "actual_weight_kg": "7.2",
            "completion_notes": "Collected and weighed on truck scale.",
            "proof_lat": str(p_lat),
            "proof_lng": str(p_lng),
            "capture_source": "camera",
            "completion_pin": p_pin or "",
            "completion_photo": (make_test_png_bytes(), "proof.png"),
        },
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert res_comp.status_code == 200

    with app.app_context():
        done_p = db.session.get(PickupRequest, p_active_id)
        # Synthetic test PNG lacks camera EXIF so Proof-of-Work routes it to PENDING_REVIEW;
        # verify fields are persisted cleanly
        assert done_p.status in ("completed", "PENDING_REVIEW")
        assert done_p.actual_weight_kg == 7.2
        assert done_p.completion_photo is not None
        assert done_p.proof_lat is not None and done_p.proof_lng is not None
        assert Notification.query.filter_by(user_id=citizen.id).count() >= 1
        assert Notification.query.filter_by(user_id=staff.id).count() >= 1
        assert AuditLog.query.filter_by(action="staff_pickup_completed").first() is not None
        photo_name = done_p.completion_photo

        # Clean up test records so DB stays tidy
        db.session.delete(db.session.get(PickupRequest, p_active_id))
        db.session.delete(db.session.get(PickupRequest, p_cancel_id))
        db.session.commit()

    # Verify completion photo is served cleanly
    photo_res = client.get(f"/uploads/collections/{photo_name}")
    assert photo_res.status_code == 200
    print("  --> Passed: Full Citizen -> Admin -> Staff pickup lifecycle, notifications, photo upload & audit log verified.")

    print("\n" + "=" * 78)
    print(" [4] Testing Fresh DB First-Admin Setup -> Admin Creates Staff -> Citizen Registers")
    print("=" * 78)
    fresh_app = create_app("testing")
    fresh_client = fresh_app.test_client()
    with fresh_app.app_context():
        db.create_all()

    # No admin exists -> /login redirects to /setup
    r_login = fresh_client.get("/login", follow_redirects=False)
    assert r_login.status_code == 302 and "/setup" in r_login.headers["Location"]

    # First-admin setup creates master admin and locks /setup
    r_setup = fresh_client.post("/setup", data={
        "username": "master_adm",
        "email": "master@ecosmart.gov",
        "full_name": "Master Admin",
        "password": "Master@1234",
        "confirm_password": "Master@1234",
    }, follow_redirects=False)
    assert r_setup.status_code == 302 and "/admin/dashboard" in r_setup.headers["Location"]

    # Calling /switch-role/staff must be blocked (403) and never show broken demo error
    r_sw = fresh_client.get("/switch-role/staff", follow_redirects=False)
    assert r_sw.status_code == 403
    assert b"Requested demonstration account not found in database" not in r_sw.data

    # Admin creates Staff account
    r_mk_staff = fresh_client.post("/users/new", data={
        "username": "field_staff_1",
        "email": "field1@ecosmart.gov",
        "full_name": "Field Officer One",
        "role": "staff",
        "password": "Staff@1234",
    }, follow_redirects=True)
    assert r_mk_staff.status_code == 200
    fresh_client.get("/logout")

    # Citizen registers via /register (cannot self-register as admin)
    r_reg = fresh_client.post("/register", data={
        "username": "cit_user_1",
        "email": "cit1@ecosmart.org",
        "full_name": "Citizen One",
        "password": "Citizen@1234",
        "confirm_password": "Citizen@1234",
    }, follow_redirects=False)
    assert r_reg.status_code == 302 and "/citizen/dashboard" in r_reg.headers["Location"]
    fresh_client.get("/logout")

    # Staff logs in via Staff portal -> /staff/dashboard
    r_stf = fresh_client.post("/login", data={
        "portal_role": "staff",
        "username": "field_staff_1",
        "password": "Staff@1234",
    }, follow_redirects=False)
    assert r_stf.status_code == 302 and "/staff/dashboard" in r_stf.headers["Location"]
    print("  --> Passed: Fresh DB setup, Admin staff creation, Citizen registration, and 3-role login verified.")

    # Verify waste-categories reference API returns 8 PUBLIC_SOURCE categories
    cat_res = client.get("/api/v1/waste-categories")
    assert cat_res.status_code == 200
    cat_json = json.loads(cat_res.data)
    assert cat_json["count"] == 8
    assert all(c["provenance"] == "PUBLIC_SOURCE" for c in cat_json["categories"])

    # Verify Admin Zones, Route Optimization, Predictive Analytics, and Citizen Leaderboard
    client.post("/login", data={"portal_role": "admin", "username": "admin", "password": "Admin@123"})
    assert client.get("/zones").status_code == 200
    assert client.get("/admin/routes").status_code == 200
    assert client.get("/admin/predictive").status_code == 200
    client.get("/logout")
    client.post("/login", data={"portal_role": "citizen", "username": "citizen_alice", "password": "Citizen@123"})
    assert client.get("/citizen/leaderboard").status_code == 302
    client.get("/logout")

    print("\n" + "=" * 78)
    print(" [ALL THREE ROLE DASHBOARD & RBAC E2E TESTS PASSED!]")
    print("=" * 78 + "\n")


if __name__ == "__main__":
    run_role_dashboard_tests()
