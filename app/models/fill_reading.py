from datetime import datetime
from app.models import db


class FillReading(db.Model):
    """Historical time-series telemetry reading from a smart bin sensor."""
    __tablename__ = "fill_readings"

    id = db.Column(db.Integer, primary_key=True)
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id", ondelete="CASCADE"), nullable=False, index=True)
    fill_level = db.Column(db.Float, nullable=False)        # 0.0 to 100.0%
    distance_cm = db.Column(db.Float, nullable=True)        # Ultrasonic sensor raw distance
    battery_level = db.Column(db.Float, nullable=True)      # Battery voltage/percentage
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    raw_payload = db.Column(db.Text, nullable=True)         # JSON sensor payload for debugging

    # Relationships
    bin = db.relationship("Bin", back_populates="readings")

    @property
    def is_simulated(self) -> bool:
        if self.raw_payload and "simulated" in self.raw_payload:
            return True
        return False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "bin_id": self.bin_id,
            "bin_code": self.bin.bin_code if self.bin else None,
            "fill_level": round(self.fill_level, 1),
            "distance_cm": round(self.distance_cm, 1) if self.distance_cm is not None else None,
            "battery_level": round(self.battery_level, 1) if self.battery_level is not None else None,
            "is_simulated": self.is_simulated,
            "source": "Simulated Telemetry" if self.is_simulated else "IoT Hardware Sensor",
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }

    def __repr__(self) -> str:
        return f"<FillReading Bin {self.bin_id}: {self.fill_level}% at {self.timestamp}>"
