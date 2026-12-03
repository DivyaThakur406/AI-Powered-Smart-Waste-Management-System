import os
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Ensure project root is in sys.path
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


def seed_database():
    """Populate SQLite database with realistic demonstration data."""
    env = os.getenv("FLASK_ENV", "development")
    app = create_app(env)
    
    with app.app_context():
        print("\n" + "=" * 65)
        print(" [ECO-SMART] Initializing and Seeding Database Schema")
        print("=" * 65)
        db.drop_all()
        db.create_all()

        # -------------------------------------------------------------
        # 1. SEED ZONES
        # -------------------------------------------------------------
        print(" [+] Seeding municipal zones...")
        zone_cbd = Zone(
            name="Central Business District",
            code="ZONE-CBD",
            description="High-density commercial center with heavy pedestrian traffic and retail waste.",
            city="Metropolis Smart City",
            center_lat=12.9716,
            center_lng=77.5946,
        )
        zone_tech = Zone(
            name="Tech Innovation Corridor",
            code="ZONE-TECH",
            description="Technology parks, universities, and commercial offices with high paper/e-waste.",
            city="Metropolis Smart City",
            center_lat=12.9850,
            center_lng=77.6050,
        )
        zone_res = Zone(
            name="Green Valley Residential",
            code="ZONE-RES",
            description="Suburban residential communities with high organic and compostable waste.",
            city="Metropolis Smart City",
            center_lat=12.9600,
            center_lng=77.5800,
        )

        db.session.add_all([zone_cbd, zone_tech, zone_res])
        db.session.flush()

        # -------------------------------------------------------------
        # 2. SEED USERS (Admin, Sanitation Staff, Citizen)
        # -------------------------------------------------------------
        print(" [+] Seeding user accounts across roles...")
        admin = User(
            username="admin",
            email="admin@ecosmart.gov",
            full_name="Dr. Eleanor Vance",
            phone="+1-555-0199",
            role="admin",
            zone_id=zone_cbd.id,
            is_active=True,
        )
        admin.set_password("Admin@123")

        staff_john = User(
            username="staff_john",
            email="john.driver@ecosmart.gov",
            full_name="John Reynolds (Driver 04)",
            phone="+1-555-0142",
            role="staff",
            zone_id=zone_cbd.id,
            is_active=True,
        )
        staff_john.set_password("Staff@123")

        staff_sarah = User(
            username="staff_sarah",
            email="sarah.sanitation@ecosmart.gov",
            full_name="Sarah Chen (Collector 12)",
            phone="+1-555-0188",
            role="staff",
            zone_id=zone_tech.id,
            is_active=True,
        )
        staff_sarah.set_password("Staff@123")

        citizen_alice = User(
            username="citizen_alice",
            email="alice.wonder@gmail.com",
            full_name="Alice Wonder",
            phone="+1-555-0177",
            role="citizen",
            zone_id=zone_res.id,
            is_active=True,
        )
        citizen_alice.set_password("Citizen@123")

        db.session.add_all([admin, staff_john, staff_sarah, citizen_alice])
        db.session.flush()

        # -------------------------------------------------------------
        # 3. SEED SMART BINS
        # -------------------------------------------------------------
        print(" [+] Seeding smart bins with telemetry coordinates...")
        bins_data = [
            # CBD Bins
            {
                "bin_code": "BIN-CBD-001",
                "zone_id": zone_cbd.id,
                "name": "CBD Metro Station Gate 2",
                "waste_type": "recyclable",
                "capacity_liters": 120.0,
                "current_fill_level": 92.5,
                "battery_level": 88.0,
                "latitude": 12.9720,
                "longitude": 77.5950,
                "address": "45 Financial Plaza, CBD",
                "status": "overflow",
            },
            {
                "bin_code": "BIN-CBD-002",
                "zone_id": zone_cbd.id,
                "name": "City Mall Food Court",
                "waste_type": "organic",
                "capacity_liters": 240.0,
                "current_fill_level": 76.0,
                "battery_level": 94.0,
                "latitude": 12.9710,
                "longitude": 77.5940,
                "address": "12 Mall Boulevard, CBD",
                "status": "near_full",
            },
            {
                "bin_code": "BIN-CBD-003",
                "zone_id": zone_cbd.id,
                "name": "Civic Center Pedestrian Walkway",
                "waste_type": "general",
                "capacity_liters": 120.0,
                "current_fill_level": 42.0,
                "battery_level": 65.0,
                "latitude": 12.9728,
                "longitude": 77.5935,
                "address": "Civic Square, CBD",
                "status": "active",
            },
            # Tech Zone Bins
            {
                "bin_code": "BIN-TCH-101",
                "zone_id": zone_tech.id,
                "name": "Cyber Towers North Wing",
                "waste_type": "hazardous",
                "capacity_liters": 80.0,
                "current_fill_level": 34.0,
                "battery_level": 91.0,
                "latitude": 12.9855,
                "longitude": 77.6045,
                "address": "Cyber Heights 2, Tech Corridor",
                "status": "active",
            },
            {
                "bin_code": "BIN-TCH-102",
                "zone_id": zone_tech.id,
                "name": "Software Campus Cafeteria",
                "waste_type": "organic",
                "capacity_liters": 200.0,
                "current_fill_level": 88.0,
                "battery_level": 15.0,
                "latitude": 12.9845,
                "longitude": 77.6060,
                "address": "Block 4 Innovation Campus",
                "status": "overflow",
            },
            {
                "bin_code": "BIN-TCH-103",
                "zone_id": zone_tech.id,
                "name": "Innovation Hub Print & Mailroom",
                "waste_type": "recyclable",
                "capacity_liters": 150.0,
                "current_fill_level": 55.0,
                "battery_level": 82.0,
                "latitude": 12.9860,
                "longitude": 77.6030,
                "address": "Hardware Labs Ave",
                "status": "active",
            },
            # Residential Bins
            {
                "bin_code": "BIN-RES-201",
                "zone_id": zone_res.id,
                "name": "Pinecrest Community Park",
                "waste_type": "organic",
                "capacity_liters": 240.0,
                "current_fill_level": 74.0,
                "battery_level": 78.0,
                "latitude": 12.9610,
                "longitude": 77.5810,
                "address": "Community Center Circle, Green Valley",
                "status": "near_full",
            },
            {
                "bin_code": "BIN-RES-202",
                "zone_id": zone_res.id,
                "name": "Maple Avenue Recycling Depot",
                "waste_type": "recyclable",
                "capacity_liters": 300.0,
                "current_fill_level": 28.0,
                "battery_level": 99.0,
                "latitude": 12.9590,
                "longitude": 77.5790,
                "address": "400 Maple Ave, Green Valley",
                "status": "active",
            },
        ]

        created_bins = []
        now = datetime.utcnow()
        for b_info in bins_data:
            smart_bin = Bin(
                bin_code=b_info["bin_code"],
                zone_id=b_info["zone_id"],
                name=b_info["name"],
                waste_type=b_info["waste_type"],
                capacity_liters=b_info["capacity_liters"],
                current_fill_level=b_info["current_fill_level"],
                battery_level=b_info["battery_level"],
                latitude=b_info["latitude"],
                longitude=b_info["longitude"],
                address=b_info["address"],
                status=b_info["status"],
                last_reading_at=now,
            )
            db.session.add(smart_bin)
            created_bins.append(smart_bin)

        db.session.flush()

        # -------------------------------------------------------------
        # 4. SEED HISTORICAL FILL READINGS
        # -------------------------------------------------------------
        print(" [+] Seeding time-series fill readings...")
        for smart_bin in created_bins:
            for step in range(5, 0, -1):
                past_time = now - timedelta(hours=step * 4)
                simulated_level = max(0.0, min(100.0, smart_bin.current_fill_level - (step * 8.5)))
                reading = FillReading(
                    bin_id=smart_bin.id,
                    fill_level=simulated_level,
                    distance_cm=max(5.0, 100.0 - simulated_level),
                    battery_level=smart_bin.battery_level + (step * 0.5),
                    timestamp=past_time,
                    raw_payload=f'{{"sensor": "hc-sr04", "voltage": 3.7, "signal_rssi": -65}}',
                )
                db.session.add(reading)

        # -------------------------------------------------------------
        # 5. SEED ALERTS
        # -------------------------------------------------------------
        print(" [+] Seeding operational alerts...")
        alert1 = Alert(
            bin_id=created_bins[0].id,  # BIN-CBD-001 (92.5%)
            zone_id=zone_cbd.id,
            alert_type="overflow",
            severity="critical",
            status="open",
            message="Bin BIN-CBD-001 has exceeded critical threshold (92.5% full). Urgent dispatch required.",
            triggered_at=now - timedelta(minutes=45),
        )
        alert2 = Alert(
            bin_id=created_bins[4].id,  # BIN-TCH-102 (battery 15%)
            zone_id=zone_tech.id,
            alert_type="battery_low",
            severity="high",
            status="open",
            message="Bin BIN-TCH-102 battery level critically low (15%). Sensor telemetry will fail soon.",
            triggered_at=now - timedelta(hours=2),
        )
        alert3 = Alert(
            bin_id=created_bins[1].id,  # BIN-CBD-002
            zone_id=zone_cbd.id,
            alert_type="near_full",
            severity="medium",
            status="acknowledged",
            message="Bin BIN-CBD-002 is at 76.0% capacity. Schedule on afternoon collection route.",
            triggered_at=now - timedelta(hours=3),
        )
        db.session.add_all([alert1, alert2, alert3])

        # -------------------------------------------------------------
        # 6. SEED COLLECTION RECORDS
        # -------------------------------------------------------------
        print(" [+] Seeding sanitation collection dispatches...")
        pickup_today = CollectionRecord(
            bin_id=created_bins[0].id,
            staff_id=staff_john.id,
            scheduled_date=now.replace(hour=14, minute=0, second=0),
            status="in_progress",
            fill_level_before=92.5,
            route_notes="High priority overflow pickup at Metro Gate 2.",
        )
        pickup_completed = CollectionRecord(
            bin_id=created_bins[2].id,
            staff_id=staff_john.id,
            scheduled_date=now - timedelta(days=1),
            collected_at=now - timedelta(days=1, hours=2),
            status="completed",
            fill_level_before=85.0,
            fill_level_after=0.0,
            waste_weight_kg=48.5,
            route_notes="Completed morning route smoothly. Replaced sensor liner.",
        )
        db.session.add_all([pickup_today, pickup_completed])

        # -------------------------------------------------------------
        # 7. SEED CLASSIFICATION LOGS
        # -------------------------------------------------------------
        print(" [+] Seeding AI classification logs...")
        log1 = ClassificationLog(
            user_id=citizen_alice.id,
            image_filename="sample_banana_peel.jpg",
            predicted_category="organic",
            confidence_score=0.964,
            recommended_bin_type="Green Organic Bin",
            feedback_is_correct=True,
            user_notes="Classified correctly in park cafeteria.",
            created_at=now - timedelta(hours=5),
        )
        log2 = ClassificationLog(
            user_id=citizen_alice.id,
            image_filename="sample_water_bottle.jpg",
            predicted_category="recyclable",
            confidence_score=0.941,
            recommended_bin_type="Blue Recyclable Bin",
            feedback_is_correct=True,
            user_notes="Plastic bottle classification.",
            created_at=now - timedelta(hours=3),
        )
        db.session.add_all([log1, log2])

        # -------------------------------------------------------------
        # 8. SEED CITIZEN REPORTS
        # -------------------------------------------------------------
        print(" [+] Seeding citizen incident reports...")
        rep1 = Report(
            user_id=citizen_alice.id,
            bin_id=created_bins[0].id,
            zone_id=zone_cbd.id,
            report_type="overflow",
            description="Litter is piling up outside the metro station bin. Please send collection.",
            latitude=12.9721,
            longitude=77.5951,
            status="investigating",
            admin_notes="Dispatched John Reynolds for immediate clearing.",
            created_at=now - timedelta(minutes=40),
        )
        db.session.add(rep1)

        db.session.commit()
        print("\n [SUCCESS] ECO-SMART Database successfully initialized and seeded!")
        print("=" * 65)
        print("  Demo Accounts Created:")
        print("  - Admin    : admin / Admin@123")
        print("  - Staff    : staff_john / Staff@123")
        print("  - Citizen  : citizen_alice / Citizen@123")
        print("=" * 65 + "\n")


if __name__ == "__main__":
    seed_database()
