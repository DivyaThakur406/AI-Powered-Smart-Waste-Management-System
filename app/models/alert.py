from datetime import datetime
from app.models import db


class Alert(db.Model):
    """System-generated or citizen-triggered alert for bin anomalies and overflow events."""
    __tablename__ = "alerts"

    id = db.Column(db.Integer, primary_key=True)
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id", ondelete="CASCADE"), nullable=False, index=True)
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id", ondelete="CASCADE"), nullable=True, index=True)
    alert_type = db.Column(db.String(30), nullable=False, index=True)  # 'overflow', 'near_full', 'battery_low', 'sensor_fault', 'tamper', 'citizen_report'
    severity = db.Column(db.String(20), nullable=False, default="medium", index=True)  # 'low', 'medium', 'high', 'critical'
    status = db.Column(db.String(20), nullable=False, default="open", index=True)      # 'open', 'acknowledged', 'resolved'
    message = db.Column(db.Text, nullable=False)
    triggered_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    resolved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Relationships
    bin = db.relationship("Bin", back_populates="alerts")
    zone = db.relationship("Zone", back_populates="alerts")
    resolved_by = db.relationship("User", back_populates="resolved_alerts")

    def resolve(self, user_id: int) -> None:
        """Mark alert as resolved with timestamp and resolver user reference."""
        self.status = "resolved"
        self.resolved_at = datetime.utcnow()
        self.resolved_by_id = user_id

    def acknowledge(self) -> None:
        """Acknowledge alert processing."""
        if self.status == "open":
            self.status = "acknowledged"

    @property
    def alert_type_display(self) -> str:
        """Human-readable alert type label."""
        mapping = {
            "overflow": "Bin Overflow",
            "bin_overflow": "Bin Overflow",
            "near_full": "Near Full Warning",
            "battery_low": "Low Battery",
            "low_battery": "Low Battery",
            "sensor_fault": "Sensor Malfunction",
            "sensor_malfunction": "Sensor Malfunction",
            "illegal_dumping": "Illegal Dumping",
            "tamper": "Illegal Dumping",
            "citizen_report": "Illegal Dumping",
            "collection_delay": "Collection Delay",
        }
        return mapping.get(self.alert_type, self.alert_type.replace("_", " ").title())

    @property
    def icon_class(self) -> str:
        """Bootstrap icon matching the alert category."""
        mapping = {
            "overflow": "bi-trash3-fill",
            "bin_overflow": "bi-trash3-fill",
            "near_full": "bi-exclamation-triangle-fill",
            "battery_low": "bi-battery-charging",
            "low_battery": "bi-battery-charging",
            "sensor_fault": "bi-cpu-fill",
            "sensor_malfunction": "bi-cpu-fill",
            "illegal_dumping": "bi-shield-slash-fill",
            "tamper": "bi-shield-slash-fill",
            "citizen_report": "bi-shield-slash-fill",
            "collection_delay": "bi-clock-history",
        }
        return mapping.get(self.alert_type, "bi-bell-fill")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "alert_code": f"#ALT-{self.id:04d}",
            "bin_id": self.bin_id,
            "bin_code": self.bin.bin_code if self.bin else "MUNICIPAL",
            "bin_name": self.bin.name if self.bin else "Smart Receptacle",
            "zone_id": self.zone_id,
            "zone_name": self.zone.name if self.zone else (self.bin.zone.name if self.bin and self.bin.zone else "General Zone"),
            "address": self.bin.address if self.bin else "Municipal Jurisdiction",
            "latitude": self.bin.latitude if self.bin else None,
            "longitude": self.bin.longitude if self.bin else None,
            "fill_level": round(self.bin.current_fill_level, 1) if self.bin else 0.0,
            "battery_level": round(self.bin.battery_level, 1) if self.bin else 0.0,
            "waste_type": self.bin.waste_type if self.bin else "general",
            "alert_type": self.alert_type,
            "alert_type_display": self.alert_type_display,
            "icon_class": self.icon_class,
            "severity": self.severity,
            "status": self.status,
            "message": self.message,
            "triggered_at": self.triggered_at.isoformat() if self.triggered_at else None,
            "triggered_at_formatted": self.triggered_at.strftime("%Y-%m-%d %H:%M") if self.triggered_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "resolved_at_formatted": self.resolved_at.strftime("%Y-%m-%d %H:%M") if self.resolved_at else None,
            "resolved_by": self.resolved_by.full_name if self.resolved_by else None,
        }

    def __repr__(self) -> str:
        return f"<Alert #{self.id} [{self.severity.upper()}] {self.alert_type} on Bin {self.bin_id}>"
