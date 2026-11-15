from datetime import datetime
from app.models import db


class CollectionRecord(db.Model):
    """Sanitation crew dispatch and pickup operational record."""
    __tablename__ = "collection_records"

    id = db.Column(db.Integer, primary_key=True)
    bin_id = db.Column(db.Integer, db.ForeignKey("bins.id", ondelete="CASCADE"), nullable=False, index=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    scheduled_date = db.Column(db.DateTime, nullable=False, index=True)
    collected_at = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(25), nullable=False, default="scheduled", index=True)  # 'scheduled', 'in_progress', 'completed', 'missed'
    fill_level_before = db.Column(db.Float, nullable=True)  # Percentage before collection
    fill_level_after = db.Column(db.Float, nullable=True, default=0.0)  # Percentage after collection
    waste_weight_kg = db.Column(db.Float, nullable=True)   # Weight in kg collected
    route_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    bin = db.relationship("Bin", back_populates="collection_records")
    staff = db.relationship("User", back_populates="collections")

    def complete_collection(self, weight_kg: float = 0.0, notes: str = None) -> None:
        """Mark collection as completed and reset bin status/fill level."""
        self.status = "completed"
        self.collected_at = datetime.utcnow()
        self.waste_weight_kg = weight_kg
        if notes:
            self.route_notes = notes
        if self.bin:
            self.fill_level_before = self.bin.current_fill_level
            self.bin.current_fill_level = 0.0
            self.bin.status = "active"
            self.fill_level_after = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "bin_id": self.bin_id,
            "bin_code": self.bin.bin_code if self.bin else None,
            "bin_name": self.bin.name if self.bin else None,
            "zone_name": self.bin.zone.name if self.bin and self.bin.zone else None,
            "staff_id": self.staff_id,
            "staff_name": self.staff.full_name if self.staff else "Unassigned",
            "scheduled_date": self.scheduled_date.isoformat() if self.scheduled_date else None,
            "collected_at": self.collected_at.isoformat() if self.collected_at else None,
            "status": self.status,
            "fill_level_before": round(self.fill_level_before, 1) if self.fill_level_before is not None else None,
            "fill_level_after": round(self.fill_level_after, 1) if self.fill_level_after is not None else None,
            "waste_weight_kg": round(self.waste_weight_kg, 2) if self.waste_weight_kg is not None else None,
            "route_notes": self.route_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<CollectionRecord #{self.id} Bin {self.bin_id} [{self.status}]>"
