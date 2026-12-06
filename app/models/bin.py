from datetime import datetime
from app.models import db


class Bin(db.Model):
    """Smart waste receptacle equipped with telemetry sensors."""
    __tablename__ = "bins"

    id = db.Column(db.Integer, primary_key=True)
    bin_code = db.Column(db.String(30), unique=True, nullable=False, index=True)  # e.g., 'BIN-DT-001'
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    waste_type = db.Column(db.String(30), nullable=False, default="general", index=True)  # 'organic', 'recyclable', 'hazardous', 'general'
    capacity_liters = db.Column(db.Float, default=120.0, nullable=False)
    current_fill_level = db.Column(db.Float, default=0.0, nullable=False)  # 0.0 to 100.0%
    battery_level = db.Column(db.Float, default=100.0, nullable=False)     # 0.0 to 100.0%
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    address = db.Column(db.String(255), nullable=True)
    status = db.Column(db.String(25), default="active", nullable=False, index=True)  # 'active', 'near_full', 'overflow', 'maintenance', 'offline'
    provenance = db.Column(db.String(20), nullable=False, default="USER_SUBMITTED")
    last_reading_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    zone = db.relationship("Zone", back_populates="bins")
    readings = db.relationship("FillReading", back_populates="bin", cascade="all, delete-orphan", lazy="dynamic", order_by="desc(FillReading.timestamp)")
    alerts = db.relationship("Alert", back_populates="bin", cascade="all, delete-orphan", order_by="desc(Alert.triggered_at)")
    collection_records = db.relationship("CollectionRecord", back_populates="bin", cascade="all, delete-orphan", order_by="desc(CollectionRecord.scheduled_date)")
    reports = db.relationship("Report", back_populates="bin")

    @property
    def is_overflow(self) -> bool:
        return self.current_fill_level >= 85.0

    @property
    def is_near_full(self) -> bool:
        return 70.0 <= self.current_fill_level < 85.0

    @property
    def waste_type_color(self) -> str:
        """Hex color code corresponding to municipal waste segregation standards."""
        colors = {
            "organic": "#10b981",    # Emerald Green
            "recyclable": "#3b82f6", # Blue
            "hazardous": "#ef4444",  # Red
            "general": "#6b7280",    # Gray
        }
        return colors.get(self.waste_type.lower(), "#6b7280")

    def update_status_from_fill(self) -> None:
        """Automatically recalculate bin status based on current fill level."""
        if self.status == "maintenance" or self.status == "offline":
            return
        if self.current_fill_level >= 85.0:
            self.status = "overflow"
        elif self.current_fill_level >= 70.0:
            self.status = "near_full"
        else:
            self.status = "active"

    def to_dict(self) -> dict:
        """Serialize bin object for API and GIS map rendering."""
        return {
            "id": self.id,
            "bin_code": self.bin_code,
            "zone_id": self.zone_id,
            "zone_name": self.zone.name if self.zone else None,
            "name": self.name,
            "waste_type": self.waste_type,
            "waste_type_color": self.waste_type_color,
            "capacity_liters": self.capacity_liters,
            "current_fill_level": round(self.current_fill_level, 1),
            "battery_level": round(self.battery_level, 1),
            "latitude": self.latitude,
            "longitude": self.longitude,
            "address": self.address,
            "status": self.status,
            "last_reading_at": self.last_reading_at.isoformat() if self.last_reading_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<Bin {self.bin_code} [{self.waste_type}] {self.current_fill_level}%>"
