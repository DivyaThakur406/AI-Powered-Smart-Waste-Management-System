import math
import random
from datetime import datetime
from sqlalchemy.orm import joinedload
from app.models import db, Bin, Zone, FillReading, Alert


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class BinService:
    """Operations for smart bin management, zones, sensor telemetry, and automated threshold alerts."""

    @staticmethod
    def create_zone(data):
        """Create a new Municipal Zone in the database with coordinate validation."""
        name = (data.get("name") or "").strip()
        code = (data.get("code") or "").strip().upper()
        city = (data.get("city") or "").strip()
        description = (data.get("description") or "").strip()

        if len(name) < 2:
            raise ValueError("Zone name must be at least 2 characters.")
        if len(code) < 2 or len(code) > 20:
            raise ValueError("Zone code must be between 2 and 20 characters (e.g. ZONE-NORTH).")
        if not city:
            raise ValueError("City / municipality name is required.")

        if Zone.query.filter((Zone.name == name) | (Zone.code == code)).first():
            raise ValueError(f"A municipal zone with name '{name}' or code '{code}' already exists.")

        try:
            center_lat = float(data["center_lat"])
            center_lng = float(data["center_lng"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("Valid numeric center latitude and longitude are required for the zone.")

        if not (-90.0 <= center_lat <= 90.0) or not (-180.0 <= center_lng <= 180.0):
            raise ValueError("Zone center GPS coordinates are out of valid bounds (lat [-90, 90], lng [-180, 180]).")
        if center_lat == 0.0 and center_lng == 0.0:
            raise ValueError("Zone center coordinates cannot be (0.0, 0.0).")

        zone = Zone(
            name=name,
            code=code,
            city=city,
            description=description or None,
            center_lat=center_lat,
            center_lng=center_lng,
        )
        db.session.add(zone)
        db.session.commit()
        return zone

    @staticmethod
    def update_zone(zone_id: int, data: dict) -> Zone:
        """Update an existing Municipal Zone."""
        zone = db.session.get(Zone, zone_id)
        if not zone:
            raise ValueError("Municipal zone not found.")
        name = (data.get("name") or zone.name).strip()
        city = (data.get("city") or zone.city).strip()
        description = (data.get("description") or "").strip()
        if len(name) < 2 or not city:
            raise ValueError("Valid zone name and city are required.")
        zone.name = name
        zone.city = city
        zone.description = description or None
        if data.get("center_lat") and data.get("center_lng"):
            lat = float(data["center_lat"])
            lng = float(data["center_lng"])
            if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lng <= 180.0):
                raise ValueError("Zone center GPS coordinates out of range.")
            zone.center_lat = lat
            zone.center_lng = lng
        db.session.commit()
        return zone

    @staticmethod
    def delete_zone(zone_id: int) -> str:
        """Delete a Municipal Zone if it has no active bins."""
        zone = db.session.get(Zone, zone_id)
        if not zone:
            raise ValueError("Municipal zone not found.")
        if len(zone.bins) > 0:
            raise ValueError(f"Cannot delete '{zone.name}' while {len(zone.bins)} smart bins are assigned to it.")
        name = zone.name
        db.session.delete(zone)
        db.session.commit()
        return name

    @staticmethod
    def get_all_bins(zone_id=None, waste_type=None, status=None, search=None):
        query = Bin.query.options(joinedload(Bin.zone))
        if zone_id:
            query = query.filter_by(zone_id=zone_id)
        if waste_type:
            query = query.filter_by(waste_type=waste_type)
        if status:
            query = query.filter_by(status=status)
        if search:
            query = query.filter(
                (Bin.name.ilike(f"%{search}%")) |
                (Bin.bin_code.ilike(f"%{search}%")) |
                (Bin.address.ilike(f"%{search}%"))
            )
        return query.order_by(Bin.current_fill_level.desc()).all()

    @staticmethod
    def get_bin(bin_id):
        return Bin.query.get_or_404(bin_id)

    @staticmethod
    def create_bin(data):
        """Register a new smart bin in a zone with strict domain, GPS, and address validation."""
        bin_code = (data.get("bin_code") or "").strip().upper()
        if not bin_code:
            raise ValueError("Bin code is required.")
        if Bin.query.filter_by(bin_code=bin_code).first():
            raise ValueError(f"Bin code '{bin_code}' is already registered.")

        name = (data.get("name") or "").strip()
        if len(name) < 2:
            raise ValueError("Bin display name / landmark must be at least 2 characters.")

        address = (data.get("address") or "").strip()
        if len(address) < 4:
            raise ValueError("A valid street address or landmark location (at least 4 characters) is required.")

        raw_zone_id = data.get("zone_id")
        if raw_zone_id is None or str(raw_zone_id).strip() == "":
            raise ValueError("Please select a valid Municipal Zone.")
        try:
            zone_id = int(raw_zone_id)
        except (TypeError, ValueError):
            raise ValueError("Invalid Municipal Zone identifier.")

        zone = db.session.get(Zone, zone_id)
        if not zone:
            raise ValueError("Selected Municipal Zone does not exist in the database.")

        waste_type = str(data.get("waste_type", "")).lower().strip()
        if waste_type not in {"organic", "recyclable", "hazardous", "general"}:
            raise ValueError(f"Invalid waste stream type: '{waste_type}'.")

        try:
            capacity = float(data.get("capacity_liters"))
        except (TypeError, ValueError):
            raise ValueError("Capacity (liters) must be a valid number.")
        if capacity <= 0 or capacity > 10000:
            raise ValueError("Capacity must be between 1 and 10,000 liters.")

        try:
            fill_val = float(data.get("current_fill_level", 0.0) or 0.0)
            bat_val = float(data.get("battery_level", 100.0) or 100.0)
        except (TypeError, ValueError):
            raise ValueError("Fill level and battery level must be valid numbers.")
        if not (0.0 <= fill_val <= 100.0):
            raise ValueError("Initial fill level must be between 0% and 100%.")
        if not (0.0 <= bat_val <= 100.0):
            raise ValueError("Battery level must be between 0% and 100%.")

        raw_lat = data.get("latitude")
        raw_lng = data.get("longitude")
        if raw_lat is None or raw_lng is None or str(raw_lat).strip() == "" or str(raw_lng).strip() == "":
            raise ValueError("Explicit GPS latitude and longitude are required; default coordinates cannot be assumed.")
        try:
            latitude = float(raw_lat)
            longitude = float(raw_lng)
        except (TypeError, ValueError):
            raise ValueError("GPS latitude and longitude must be valid decimal numbers.")

        if not (-90.0 <= latitude <= 90.0) or not (-180.0 <= longitude <= 180.0):
            raise ValueError("GPS coordinates out of valid geographic bounds (lat [-90, 90], lng [-180, 180]).")
        if latitude == 0.0 and longitude == 0.0:
            raise ValueError("GPS coordinates (0.0, 0.0) are not valid for a municipal bin placement.")

        # Consistency check: verify entered GPS coordinates fall within 100 km of the selected Municipal Zone
        if zone.center_lat is not None and zone.center_lng is not None:
            dist_km = _haversine_km(latitude, longitude, zone.center_lat, zone.center_lng)
            if dist_km > 100.0:
                raise ValueError(
                    f"GPS coordinates ({latitude:.4f}, {longitude:.4f}) are {dist_km:.1f} km away from "
                    f"selected Municipal Zone '{zone.name}' (center: {zone.center_lat:.4f}, {zone.center_lng:.4f}). "
                    f"Please verify the address/coordinates or create the matching Municipal Zone."
                )

        new_bin = Bin(
            bin_code=bin_code,
            zone_id=zone_id,
            name=name,
            waste_type=waste_type,
            capacity_liters=capacity,
            current_fill_level=fill_val,
            battery_level=bat_val,
            latitude=latitude,
            longitude=longitude,
            address=address,
            status=data.get("status", "active"),
            last_reading_at=datetime.utcnow(),
        )
        new_bin.update_status_from_fill()
        db.session.add(new_bin)
        db.session.flush()

        # Initial baseline reading
        reading = FillReading(
            bin_id=new_bin.id,
            fill_level=new_bin.current_fill_level,
            distance_cm=max(5.0, 100.0 - new_bin.current_fill_level),
            battery_level=new_bin.battery_level,
            timestamp=datetime.utcnow(),
        )
        db.session.add(reading)
        db.session.commit()
        return new_bin

    @staticmethod
    def update_fill_telemetry(bin_id, new_fill_level, battery_level=None, source="iot_sensor"):
        """Update bin telemetry and auto-evaluate alert thresholds."""
        import json
        smart_bin = Bin.query.get_or_404(bin_id)
        smart_bin.current_fill_level = max(0.0, min(100.0, float(new_fill_level)))
        if battery_level is not None:
            smart_bin.battery_level = max(0.0, min(100.0, float(battery_level)))
        smart_bin.last_reading_at = datetime.utcnow()
        smart_bin.update_status_from_fill()

        # Record time-series reading with verified telemetry source tag
        reading = FillReading(
            bin_id=smart_bin.id,
            fill_level=smart_bin.current_fill_level,
            distance_cm=max(5.0, 100.0 - smart_bin.current_fill_level),
            battery_level=smart_bin.battery_level,
            timestamp=datetime.utcnow(),
            raw_payload=json.dumps({"source": source, "simulated": source == "simulated", "recorded_at": datetime.utcnow().isoformat()}),
        )
        db.session.add(reading)

        # Automated alert checking
        now = datetime.utcnow()
        if smart_bin.current_fill_level >= 85.0:
            existing_alert = Alert.query.filter_by(
                bin_id=smart_bin.id,
                alert_type="overflow",
                status="open"
            ).first()
            if not existing_alert:
                alert = Alert(
                    bin_id=smart_bin.id,
                    zone_id=smart_bin.zone_id,
                    alert_type="overflow",
                    severity="critical" if smart_bin.current_fill_level >= 90.0 else "high",
                    status="open",
                    message=f"Critical overflow alert: {smart_bin.bin_code} ({smart_bin.name}) at {smart_bin.current_fill_level:.1f}% capacity. Immediate sanitation dispatch required.",
                    triggered_at=now,
                )
                db.session.add(alert)
        elif smart_bin.current_fill_level >= 70.0:
            existing_alert = Alert.query.filter_by(
                bin_id=smart_bin.id,
                alert_type="near_full",
                status="open"
            ).first()
            if not existing_alert:
                alert = Alert(
                    bin_id=smart_bin.id,
                    zone_id=smart_bin.zone_id,
                    alert_type="near_full",
                    severity="medium",
                    status="open",
                    message=f"Near full warning: {smart_bin.bin_code} ({smart_bin.name}) has reached {smart_bin.current_fill_level:.1f}% capacity. Schedule collection route.",
                    triggered_at=now,
                )
                db.session.add(alert)

        # Low battery automated threshold check (<= 20%)
        if smart_bin.battery_level <= 20.0:
            existing_battery_alert = Alert.query.filter_by(
                bin_id=smart_bin.id,
                alert_type="battery_low",
                status="open"
            ).first()
            if not existing_battery_alert:
                alert = Alert(
                    bin_id=smart_bin.id,
                    zone_id=smart_bin.zone_id,
                    alert_type="battery_low",
                    severity="high" if smart_bin.battery_level <= 10.0 else "medium",
                    status="open",
                    message=f"Low battery warning: {smart_bin.bin_code} ({smart_bin.name}) sensor battery depleted to {smart_bin.battery_level:.1f}%. Maintenance required.",
                    triggered_at=now,
                )
                db.session.add(alert)

        # Sensor malfunction check (if maintenance status)
        if smart_bin.status == "maintenance":
            existing_sensor_alert = Alert.query.filter_by(
                bin_id=smart_bin.id,
                alert_type="sensor_fault",
                status="open"
            ).first()
            if not existing_sensor_alert:
                alert = Alert(
                    bin_id=smart_bin.id,
                    zone_id=smart_bin.zone_id,
                    alert_type="sensor_fault",
                    severity="high",
                    status="open",
                    message=f"Sensor malfunction: {smart_bin.bin_code} ({smart_bin.name}) ultrasonic telemetry offline or reading erratic.",
                    triggered_at=now,
                )
                db.session.add(alert)

        db.session.commit()
        return smart_bin

    @staticmethod
    def ensure_realistic_alerts_seeded():
        """Ensure SQLite contains realistic operational alerts across all 6 categories and statuses."""
        from datetime import timedelta
        open_count = Alert.query.filter(Alert.status.in_(["open", "acknowledged"])).count()
        if open_count >= 4:
            return  # Sufficient active operational alerts already present

        bins = Bin.query.all()
        if not bins:
            return

        bin_map = {b.bin_code: b for b in bins}
        now = datetime.utcnow()

        sample_alerts = [
            {
                "bin_code": "BIN-TCH-102",
                "alert_type": "overflow",
                "severity": "critical",
                "status": "open",
                "message": "Critical bin overflow: Software Campus Cafeteria receptacle has reached 88.0% capacity. Rapid sanitation pickup dispatched.",
                "triggered_at": now - timedelta(minutes=24),
            },
            {
                "bin_code": "BIN-CBD-002",
                "alert_type": "near_full",
                "severity": "medium",
                "status": "acknowledged",
                "message": "Near full warning: City Mall Food Court smart bin is at 76.0% capacity. Queued for scheduled afternoon collection.",
                "triggered_at": now - timedelta(hours=1, minutes=15),
            },
            {
                "bin_code": "BIN-TCH-102",
                "alert_type": "battery_low",
                "severity": "high",
                "status": "open",
                "message": "Low battery alert: Telemetry sensor cell on Software Campus Cafeteria dropped to 15.0%. Battery replacement needed.",
                "triggered_at": now - timedelta(hours=2, minutes=30),
            },
            {
                "bin_code": "BIN-CBD-003",
                "alert_type": "sensor_fault",
                "severity": "high",
                "status": "open",
                "message": "Sensor malfunction: Optical telemetry sensor on Civic Center Pedestrian Walkway reporting intermittent signal loss.",
                "triggered_at": now - timedelta(hours=4, minutes=10),
            },
            {
                "bin_code": "BIN-RES-201",
                "alert_type": "illegal_dumping",
                "severity": "critical",
                "status": "open",
                "message": "Illegal dumping event detected: Bulky commercial construction waste and furniture abandoned beside Pinecrest Community Park bin.",
                "triggered_at": now - timedelta(minutes=55),
            },
            {
                "bin_code": "BIN-RES-202",
                "alert_type": "collection_delay",
                "severity": "medium",
                "status": "acknowledged",
                "message": "Collection delay: Scheduled sanitation vehicle route on Maple Avenue delayed due to road maintenance.",
                "triggered_at": now - timedelta(hours=3, minutes=45),
            },
        ]

        for item in sample_alerts:
            target_bin = bin_map.get(item["bin_code"]) or bins[0]
            # Check if this exact alert type already exists in open/ack
            existing = Alert.query.filter_by(
                bin_id=target_bin.id,
                alert_type=item["alert_type"],
                status=item["status"]
            ).first()
            if not existing:
                alt = Alert(
                    bin_id=target_bin.id,
                    zone_id=target_bin.zone_id,
                    alert_type=item["alert_type"],
                    severity=item["severity"],
                    status=item["status"],
                    message=item["message"],
                    triggered_at=item["triggered_at"],
                )
                db.session.add(alt)

        db.session.commit()

    @staticmethod
    def simulate_telemetry_wave():
        """Simulate live IoT sensor updates across all active bins."""
        bins = Bin.query.filter(Bin.status != "maintenance").all()
        updated_count = 0
        for b in bins:
            # Random drift between +3% to +12%
            delta = random.uniform(3.0, 12.0)
            new_level = b.current_fill_level + delta
            # If reaches > 100, clamp or wrap
            if new_level > 100.0:
                new_level = 100.0
            new_battery = max(10.0, b.battery_level - random.uniform(0.1, 0.4))
            BinService.update_fill_telemetry(b.id, new_level, new_battery, source="simulated")
            updated_count += 1
        return updated_count
