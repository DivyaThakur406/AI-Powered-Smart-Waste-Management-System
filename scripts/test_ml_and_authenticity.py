import io
import os
import sys
import tempfile
from pathlib import Path
from PIL import Image

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from app.models import db, User, ClassificationLog
from app.services.authenticity_service import verify_image_authenticity


def run_tests():
    app = create_app("testing")
    client = app.test_client()

    with app.app_context():
        db.create_all()
        admin = User(username="t_admin", email="t_admin@eco.test", full_name="Test Admin", role="admin", is_active=True)
        admin.set_password("StrongPass123!")
        staff = User(username="t_staff", email="t_staff@eco.test", full_name="Test Staff", role="staff", is_active=True)
        staff.set_password("StrongPass123!")
        citizen = User(username="t_citizen", email="t_citizen@eco.test", full_name="Test Citizen", role="citizen", is_active=True)
        citizen.set_password("StrongPass123!")
        db.session.add_all([admin, staff, citizen])
        db.session.commit()
        ids = {"admin": admin.id, "staff": staff.id, "citizen": citizen.id}

    def login_as(role):
        with client.session_transaction() as sess:
            sess["_user_id"] = str(ids[role])
            sess["_fresh"] = True

    # 1. Login page has NO demo buttons and demo shortcuts are blocked
    res_login = client.get("/login")
    assert res_login.status_code == 200
    assert b"1-Click Evaluation" not in res_login.data
    assert b"quick=" not in res_login.data
    assert client.get("/switch-role/admin").status_code == 403

    # 2. Cross-role 403 enforcement on ML, GPS, and Shift endpoints
    login_as("citizen")
    assert client.get("/admin/api/ml-insights").status_code == 403
    assert client.get("/staff/api/ml-insights").status_code == 403
    assert client.post("/staff/api/location", json={"latitude": 12.97, "longitude": 77.59}).status_code == 403
    assert client.post("/staff/api/shift-status", json={"shift_status": "on_break"}).status_code == 403
    r_cit = client.get("/citizen/api/ml-forecast")
    assert r_cit.status_code == 200
    assert r_cit.get_json()["unlocked"] is False  # < 3 completed pickups

    login_as("staff")
    assert client.get("/admin/api/ml-insights").status_code == 403
    assert client.get("/citizen/api/ml-forecast").status_code == 403
    r_stf = client.get("/staff/api/ml-insights")
    assert r_stf.status_code == 200
    assert "overflow_forecast" in r_stf.get_json() and "ranked_tasks" in r_stf.get_json()
    assert client.post("/staff/api/shift-status", json={"shift_status": "on_break"}).status_code == 200
    assert client.post("/staff/api/location", json={"latitude": 12.9716, "longitude": 77.5946}).status_code == 200

    login_as("admin")
    assert client.get("/citizen/api/ml-forecast").status_code == 403
    assert client.get("/staff/api/ml-insights").status_code == 403
    r_adm = client.get("/admin/api/ml-insights")
    assert r_adm.status_code == 200
    adm_json = r_adm.get_json()
    assert "demand_forecast" in adm_json and "anomaly_fraud" in adm_json

    # 3. Image authenticity verifier: stripped EXIF, AI software tag, and duplicate detection
    with app.app_context():
        with tempfile.TemporaryDirectory() as tmpdir:
            # 3a. Stripped-EXIF synthetic flat image
            p1 = Path(tmpdir) / "stripped.jpg"
            Image.new("RGB", (256, 256), color=(120, 180, 90)).save(p1, format="JPEG")
            res1 = verify_image_authenticity(p1, capture_source="upload")
            assert res1["needs_admin_review"] is True
            assert res1["authenticity_label"] in ("SUSPICIOUS_DOWNLOADED", "LIKELY_AI_GENERATED")
            assert any("Missing camera EXIF" in r for r in res1["authenticity_reasons"])

            # 3b. Image with Photoshop/Midjourney EXIF Software tag
            p2 = Path(tmpdir) / "ai_tagged.jpg"
            img2 = Image.new("RGB", (256, 256), color=(50, 100, 150))
            exif = img2.getexif()
            exif[305] = "Midjourney v6"
            img2.save(p2, format="JPEG", exif=exif)
            res2 = verify_image_authenticity(p2, capture_source="upload")
            assert res2["needs_admin_review"] is True
            assert res2["authenticity_label"] == "LIKELY_AI_GENERATED"

            # 3c. Duplicate detection against PostgreSQL/SQLite ClassificationLog
            db.session.add(ClassificationLog(
                user_id=ids["citizen"],
                image_filename="dup_test.jpg",
                predicted_category="plastic",
                confidence_score=0.92,
                recommended_bin_type="Blue Bin",
                image_sha256=res1["sha256"],
                image_phash=res1["phash"],
            ))
            db.session.commit()
            res3 = verify_image_authenticity(p1, capture_source="camera")
            assert res3["is_duplicate"] is True
            assert res3["needs_admin_review"] is True

    print("ALL ML, AUTHENTICITY, GPS, AND 403 RBAC UNIT TESTS PASSED!")


if __name__ == "__main__":
    run_tests()
