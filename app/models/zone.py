from datetime import datetime
from app.models import db


class Zone(db.Model):
    """Geographic or operational zone within the municipality/campus."""
    __tablename__ = "zones"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False, index=True)
    code = db.Column(db.String(20), unique=True, nullable=False, index=True)  # e.g., 'ZONE-CENTRAL'
    description = db.Column(db.Text, nullable=True)
    city = db.Column(db.String(100), default="Smart City Metro", nullable=False)
    center_lat = db.Column(db.Float, nullable=False)
    center_lng = db.Column(db.Float, nullable=False)
    provenance = db.Column(db.String(20), nullable=False, default="USER_SUBMITTED")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    bins = db.relationship("Bin", back_populates="zone", cascade="all, delete-orphan", lazy="select")
    users = db.relationship("User", back_populates="zone")
    alerts = db.relationship("Alert", back_populates="zone", cascade="all, delete-orphan")
    reports = db.relationship("Report", back_populates="zone")

    @property
    def total_bins(self) -> int:
        return len(self.bins)

    @property
    def active_alerts_count(self) -> int:
        return sum(1 for alert in self.alerts if alert.status in ["open", "acknowledged"])

    def to_dict(self, include_counts: bool = True) -> dict:
        """Serialize zone object."""
        data = {
            "id": self.id,
            "name": self.name,
            "code": self.code,
            "description": self.description,
            "city": self.city,
            "center_lat": self.center_lat,
            "center_lng": self.center_lng,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_counts:
            data["total_bins"] = self.total_bins
            data["active_alerts"] = self.active_alerts_count
        return data

    def __repr__(self) -> str:
        return f"<Zone {self.code}: {self.name}>"
