import io
import sys
from pathlib import Path
from PIL import Image

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.models import db, User, Bin, Alert, CollectionRecord, Report, ClassificationLog
from scripts.test_helpers import create_csrf_client


def generate_test_image(color=(34, 139, 34)):
    """Generate a simple in-memory JPEG test image."""
    img = Image.new("RGB", (224, 224), color=color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    return buf


def test_complete_workflows():
    print("\n" + "=" * 70)
    print(" [ECO-SMART] Testing End-to-End User Workflows & Form Submissions")
    print("=" * 70)

    app = create_app("development")
    client = create_csrf_client(app)

    with app.app_context():
        # Clean up any leftover test bin from previous runs to ensure test idempotency
        old_test_bin = Bin.query.filter_by(bin_code="BIN-TEST-999").first()
        if old_test_bin:
            Alert.query.filter_by(bin_id=old_test_bin.id).delete()
            CollectionRecord.query.filter_by(bin_id=old_test_bin.id).delete()
            Report.query.filter_by(bin_id=old_test_bin.id).delete()
            from app.models import FillReading
            FillReading.query.filter_by(bin_id=old_test_bin.id).delete()
            db.session.delete(old_test_bin)
            db.session.commit()

        admin = User.query.filter_by(username="admin").first()
        staff = User.query.filter_by(username="staff_john").first()
        citizen = User.query.filter_by(username="citizen_alice").first()
        admin_id = admin.id
        staff_id = staff.id
        staff_name = staff.full_name
        citizen_id = citizen.id

    # 1. Test AI Waste Classification POST
    print("\n[Workflow 1] Testing AI Waste Classification (POST /scanner)...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(citizen_id)

    test_img = generate_test_image(color=(50, 180, 50))  # Greenish image
    data = {
        "image": (test_img, "banana_peel_test.jpg"),
        "notes": "Food waste test from cafeteria",
    }
    res = client.post("/scanner", data=data, content_type="multipart/form-data", follow_redirects=True)
    assert res.status_code == 200
    assert b"Classified as" in res.data
    with app.app_context():
        latest_log = ClassificationLog.query.order_by(ClassificationLog.created_at.desc()).first()
        assert latest_log is not None
        assert "banana_peel_test" in latest_log.image_filename
    print(f"  --> Passed: AI Scanner processed image, predicted '{latest_log.predicted_category}' ({latest_log.confidence_score * 100:.1f}%), and saved log to SQLite!")

    # 2. Test Adding a Smart Bin (POST /bins/new)
    print("\n[Workflow 2] Testing Register New Bin (POST /bins/new)...")
    with client.session_transaction() as sess:
        sess["_user_id"] = str(admin_id)

    bin_data = {
        "bin_code": "BIN-TEST-999",
        "zone_id": 1,
        "name": "East Campus Library Plaza",
        "waste_type": "recyclable",
        "capacity_liters": 150,
        "current_fill_level": 12.0,
        "battery_level": 95.0,
        "latitude": 12.9735,
        "longitude": 77.5960,
        "address": "Library Plaza Ave",
    }
    res = client.post("/bins/new", data=bin_data, follow_redirects=True)
    assert res.status_code == 200
    with app.app_context():
        created = Bin.query.filter_by(bin_code="BIN-TEST-999").first()
        assert created is not None
        assert created.capacity_liters == 150.0
        created_id = created.id
    print(f"  --> Passed: Bin '{created.bin_code}' created and saved to SQLite with initial fill reading!")

    # 3. Test Telemetry Sensor Update (POST /bins/<id>/update-fill)
    print("\n[Workflow 3] Testing Telemetry Sensor Update (POST /bins/<id>/update-fill)...")
    res = client.post(f"/bins/{created_id}/update-fill", data={"fill_level": 89.5, "battery_level": 84.0}, follow_redirects=True)
    assert res.status_code == 200
    with app.app_context():
        updated_bin = db.session.get(Bin, created_id)
        assert updated_bin.current_fill_level == 89.5
        assert updated_bin.status == "overflow"
        # Check that auto-alert was generated!
        overflow_alert = Alert.query.filter_by(bin_id=created_id, alert_type="overflow").order_by(Alert.id.desc()).first()
        assert overflow_alert is not None
        assert overflow_alert.status == "open"
        overflow_alert_id = overflow_alert.id
    print(f"  --> Passed: Fill level updated to 89.5%. Bin automatically transitioned to 'overflow' and triggered Critical Alert #{overflow_alert_id}!")

    # 4. Test Scheduling a Collection (POST /collections/new)
    print("\n[Workflow 4] Testing Schedule Collection Dispatch (POST /collections/new)...")
    sched_data = {
        "bin_id": created_id,
        "staff_id": staff_id,
        "scheduled_date": "2026-11-02T10:00",
        "route_notes": "Urgent overflow collection",
    }
    res = client.post("/collections/new", data=sched_data, follow_redirects=True)
    assert res.status_code == 200
    with app.app_context():
        pickup = CollectionRecord.query.filter_by(bin_id=created_id, status="scheduled").first()
        assert pickup is not None
        pickup_id = pickup.id
    print(f"  --> Passed: Collection dispatch #{pickup_id} scheduled for staff {staff_name}!")

    # 5. Test Completing Collection (POST /collections/<id>/complete)
    print("\n[Workflow 5] Testing Complete Pickup & Reset Fill (POST /collections/<id>/complete)...")
    complete_data = {
        "waste_weight_kg": 45.2,
        "route_notes": "Emptied bin, sanitized interior, telemetry active",
    }
    res = client.post(f"/collections/{pickup_id}/complete", data=complete_data, follow_redirects=True)
    assert res.status_code == 200
    with app.app_context():
        comp_record = db.session.get(CollectionRecord, pickup_id)
        assert comp_record.status == "completed"
        assert comp_record.waste_weight_kg == 45.2
        # Check that bin was reset!
        serviced_bin = db.session.get(Bin, created_id)
        assert serviced_bin.current_fill_level == 0.0
        assert serviced_bin.status == "active"
        # Check that overflow alert was auto-resolved!
        res_alert = db.session.get(Alert, overflow_alert_id)
        assert res_alert.status == "resolved"
    print(f"  --> Passed: Pickup completed! Logged 45.2 kg. Bin reset to 0% fill level. Overflow alert auto-resolved!")

    # 6. Test Filing a Citizen Incident Report (POST /reports/new)
    print("\n[Workflow 6] Testing Submit Citizen Report (POST /reports/new)...")
    rep_img = generate_test_image(color=(200, 50, 50))
    rep_data = {
        "report_type": "damage",
        "description": "Lid hinge broken and optical window smudged.",
        "bin_id": created_id,
        "zone_id": 1,
        "latitude": 12.9735,
        "longitude": 77.5960,
        "photo": (rep_img, "damaged_lid.jpg"),
    }
    res = client.post("/reports/new", data=rep_data, content_type="multipart/form-data", follow_redirects=True)
    assert res.status_code == 200
    with app.app_context():
        incident = Report.query.filter_by(bin_id=created_id, report_type="damage").first()
        assert incident is not None
        assert incident.status == "pending"
    print(f"  --> Passed: Citizen report #{incident.id} filed with photo attachment and stored in SQLite!")

    print("\n" + "=" * 70)
    print(" [ALL END-TO-END WORKFLOWS COMPLETED AND PERSISTED IN SQLITE!]")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    test_complete_workflows()
