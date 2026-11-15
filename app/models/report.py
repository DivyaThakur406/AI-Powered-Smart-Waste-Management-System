from datetime import datetime
from app.models import db


class Report(db.Model):
    """Citizen or field reports of bin issues, overflows, and illegal dumping."""
    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id", ondelete="SET NULL"), nullable=True, index=True)
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id", ondelete="SET NULL"), nullable=True, index=True)
    report_type = db.Column(db.String(40), nullable=False, index=True)  # 'overflow', 'damage', 'illegal_dumping', 'missed_pickup', 'general'
    description = db.Column(db.Text, nullable=False)
    image_filename = db.Column(db.String(255), nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    status = db.Column(db.String(25), default="pending", nullable=False, index=True)  # 'pending', 'investigating', 'resolved', 'dismissed'
    admin_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    user = db.relationship("User", back_populates="reports")
    bin = db.relationship("Bin", back_populates="reports")
    zone = db.relationship("Zone", back_populates="reports")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "reported_by": self.user.full_name if self.user else "Anonymous Citizen",
            "bin_id": self.bin_id,
            "bin_code": self.bin.bin_code if self.bin else None,
            "zone_id": self.zone_id,
            "zone_name": self.zone.name if self.zone else (self.bin.zone.name if self.bin and self.bin.zone else None),
            "report_type": self.report_type,
            "description": self.description,
            "image_filename": self.image_filename,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "status": self.status,
            "admin_notes": self.admin_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<Report #{self.id} [{self.report_type}] Status: {self.status}>"
