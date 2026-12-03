import os
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Ensure UTF-8 output encoding across consoles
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


def init_database():
    """
    Production-safe database initialization script.
    - Idempotent: Never drops existing tables or data.
    - Creates all schema tables if not present.
    - Seeds default roles and essential zones/bins if database is empty.
    """
    env = os.getenv("FLASK_ENV", "production")
    print(f"\n==================================================================")
    print(f" [ECO-SMART] Initializing Database (Environment: {env})")
    print(f"==================================================================")

    app = create_app(env)

    with app.app_context():
        # 1. Create tables idempotently
        db.create_all()
        print(" [+] Schema tables verified/created successfully.")

        # 2. Seed Zones if empty
        zone_count = Zone.query.count()
        if zone_count == 0:
            print(" [+] Seeding initial municipal zones...")
            zones = [
                Zone(
                    name="Central Business District",
                    code="ZONE-CBD",
                    description="High-density commercial center with heavy pedestrian traffic and retail waste.",
                    city="Metropolis Smart City",
                    center_lat=12.9716,
                    center_lng=77.5946,
                ),
                Zone(
                    name="Tech Innovation Corridor",
                    code="ZONE-TECH",
                    description="Technology parks, universities, and commercial offices with high paper/e-waste.",
                    city="Metropolis Smart City",
                    center_lat=12.9850,
                    center_lng=77.6050,
                ),
                Zone(
                    name="Green Valley Residential",
                    code="ZONE-RES",
                    description="Residential neighborhoods, public parks, and residential composting facilities.",
                    city="Metropolis Smart City",
                    center_lat=12.9550,
                    center_lng=77.5800,
                ),
                Zone(
                    name="Industrial Logistics Zone",
                    code="ZONE-IND",
                    description="Light industrial and logistics warehouses requiring scheduled bulk collections.",
                    city="Metropolis Smart City",
                    center_lat=12.9300,
                    center_lng=77.6200,
                ),
            ]
            db.session.add_all(zones)
            db.session.commit()
            print(f"     Created {len(zones)} municipal zones.")
        else:
            print(f" [i] Zones already exist ({zone_count} zones found).")

        # 3. Seed Users if empty
        admin_user = User.query.filter_by(role="admin").first()
        if not admin_user:
            admin_username = os.getenv("ADMIN_USERNAME", "admin").strip()
            admin_email = os.getenv("ADMIN_EMAIL", "admin@ecosmart.gov").strip()
            admin_full_name = os.getenv("ADMIN_FULL_NAME", "Master Administrator").strip()
            admin_password = os.getenv("ADMIN_PASSWORD", "Admin@12345").strip()

            print(f" [+] Creating Master Administrator account ('{admin_username}')...")
            admin = User(
                username=admin_username,
                email=admin_email,
                full_name=admin_full_name,
                role="admin",
                is_active=True,
            )
            admin.set_password(admin_password)
            db.session.add(admin)
            db.session.commit()
            print(f"     Admin account ready. Email: {admin_email}")
        else:
            print(f" [i] Master Administrator exists ('{admin_user.username}').")

        # Ensure Staff Account exists for demonstrations
        staff_user = User.query.filter_by(role="staff").first()
        first_zone = Zone.query.first()
        if not staff_user:
            print(" [+] Creating default Sanitation Staff account ('staff_john')...")
            staff = User(
                username=os.getenv("STAFF_USERNAME", "staff_john").strip(),
                email=os.getenv("STAFF_EMAIL", "staff@ecosmart.gov").strip(),
                full_name="Officer John Davis",
                role="staff",
                is_active=True,
                zone_id=first_zone.id if first_zone else None,
            )
            staff.set_password(os.getenv("STAFF_PASSWORD", "Staff@12345").strip())
            db.session.add(staff)
            db.session.commit()

        # Ensure Citizen Account exists for demonstrations
        citizen_user = User.query.filter_by(role="citizen").first()
        if not citizen_user:
            print(" [+] Creating default Citizen account ('citizen_sarah')...")
            citizen = User(
                username=os.getenv("CITIZEN_USERNAME", "citizen_sarah").strip(),
                email=os.getenv("CITIZEN_EMAIL", "citizen@ecosmart.gov").strip(),
                full_name="Sarah Jenkins",
                role="citizen",
                is_active=True,
                zone_id=first_zone.id if first_zone else None,
            )
            citizen.set_password(os.getenv("CITIZEN_PASSWORD", "Citizen@12345").strip())
            db.session.add(citizen)
            db.session.commit()

        # 4. Seed Initial Smart Bins if empty
        bin_count = Bin.query.count()
        if bin_count == 0:
            print(" [+] Seeding initial Smart Bins with telemetry data...")
            zones = Zone.query.all()
            z_map = {z.code: z.id for z in zones}

            initial_bins = [
                Bin(
                    bin_code="BIN-CBD-001",
                    name="MG Road Metro North",
                    waste_type="organic",
                    capacity_liters=240,
                    current_fill_level=92.5,
                    status="overflow",
                    battery_level=88.0,
                    address="MG Road Metro Station North Exit",
                    latitude=12.9755,
                    longitude=77.6068,
                    zone_id=z_map.get("ZONE-CBD"),
                    last_reading_at=datetime.utcnow(),
                ),
                Bin(
                    bin_code="BIN-CBD-002",
                    name="Church Street Commercial Plaza",
                    waste_type="recyclable",
                    capacity_liters=240,
                    current_fill_level=76.0,
                    status="near_full",
                    battery_level=94.0,
                    address="Church Street Commercial Plaza",
                    latitude=12.9748,
                    longitude=77.6052,
                    zone_id=z_map.get("ZONE-CBD"),
                    last_reading_at=datetime.utcnow() - timedelta(minutes=15),
                ),
                Bin(
                    bin_code="BIN-TECH-001",
                    name="Tech Park Tower B E-Waste",
                    waste_type="hazardous",
                    capacity_liters=120,
                    current_fill_level=35.0,
                    status="active",
                    battery_level=72.0,
                    address="Tech Park Tower B - E-Waste Kiosk",
                    latitude=12.9862,
                    longitude=77.6080,
                    zone_id=z_map.get("ZONE-TECH"),
                    last_reading_at=datetime.utcnow() - timedelta(minutes=30),
                ),
                Bin(
                    bin_code="BIN-TECH-002",
                    name="Innovation Center Cafeteria",
                    waste_type="recyclable",
                    capacity_liters=360,
                    current_fill_level=88.0,
                    status="overflow",
                    battery_level=85.0,
                    address="Innovation Center Cafeteria",
                    latitude=12.9835,
                    longitude=77.6030,
                    zone_id=z_map.get("ZONE-TECH"),
                    last_reading_at=datetime.utcnow() - timedelta(minutes=5),
                ),
                Bin(
                    bin_code="BIN-RES-001",
                    name="Green Valley Community Park Gate 1",
                    waste_type="organic",
                    capacity_liters=240,
                    current_fill_level=42.0,
                    status="active",
                    battery_level=91.0,
                    address="Green Valley Community Park Gate 1",
                    latitude=12.9560,
                    longitude=77.5815,
                    zone_id=z_map.get("ZONE-RES"),
                    last_reading_at=datetime.utcnow() - timedelta(minutes=40),
                ),
                Bin(
                    bin_code="BIN-RES-002",
                    name="Sunset Avenue Market Center",
                    waste_type="general",
                    capacity_liters=240,
                    current_fill_level=72.5,
                    status="near_full",
                    battery_level=18.0,
                    address="Sunset Avenue Market Center",
                    latitude=12.9540,
                    longitude=77.5790,
                    zone_id=z_map.get("ZONE-RES"),
                    last_reading_at=datetime.utcnow() - timedelta(minutes=20),
                ),
            ]
            db.session.add_all(initial_bins)
            db.session.commit()
            print(f"     Seeded {len(initial_bins)} smart bins.")

            # Seed telemetry and alerts for the overflowing / nearly full bins
            for b in initial_bins:
                reading = FillReading(
                    bin_id=b.id,
                    fill_level=b.current_fill_level,
                    distance_cm=round(100.0 - b.current_fill_level, 1),
                    battery_level=b.battery_level,
                    timestamp=b.last_reading_at or datetime.utcnow(),
                )
                db.session.add(reading)

                if b.current_fill_level >= 85.0:
                    alert = Alert(
                        bin_id=b.id,
                        zone_id=b.zone_id,
                        alert_type="overflow",
                        severity="critical",
                        message=f"Smart Bin {b.bin_code} has exceeded critical threshold ({b.current_fill_level:.1f}%).",
                        status="open",
                        triggered_at=datetime.utcnow() - timedelta(minutes=10),
                    )
                    db.session.add(alert)
                elif b.current_fill_level >= 70.0:
                    alert = Alert(
                        bin_id=b.id,
                        zone_id=b.zone_id,
                        alert_type="near_full",
                        severity="high",
                        message=f"Smart Bin {b.bin_code} fill level is high ({b.current_fill_level:.1f}%).",
                        status="open",
                        triggered_at=datetime.utcnow() - timedelta(minutes=25),
                    )
                    db.session.add(alert)

                if b.battery_level and b.battery_level < 20.0:
                    alert_bat = Alert(
                        bin_id=b.id,
                        zone_id=b.zone_id,
                        alert_type="battery_low",
                        severity="medium",
                        message=f"Smart Bin {b.bin_code} ultrasonic telemetry sensor battery low ({b.battery_level:.1f}%).",
                        status="open",
                        triggered_at=datetime.utcnow() - timedelta(minutes=45),
                    )
                    db.session.add(alert_bat)

            db.session.commit()
            print("     Seeded initial sensor telemetry and incident alerts.")
        else:
            print(f" [i] Smart Bins already exist ({bin_count} bins found).")

        print("==================================================================")
        print(" [ECO-SMART] Database initialization completed successfully!")
        print("==================================================================\n")


if __name__ == "__main__":
    init_database()
