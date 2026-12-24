from datetime import datetime
from app.models import db


class PickupRequest(db.Model):
    """Citizen-scheduled waste collection request assigned to and fulfilled by Sanitation Staff."""
    __tablename__ = "pickup_requests"

    id = db.Column(db.Integer, primary_key=True)
    request_code = db.Column(db.String(24), unique=True, nullable=False, index=True)
    citizen_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id", ondelete="SET NULL"), nullable=True, index=True)

    waste_category = db.Column(db.String(40), nullable=False, default="recyclable", index=True)
    estimated_weight_kg = db.Column(db.Float, nullable=False, default=5.0)
    actual_weight_kg = db.Column(db.Float, nullable=True)

    address = db.Column(db.String(255), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    preferred_date = db.Column(db.DateTime, nullable=False, index=True)
    notes = db.Column(db.Text, nullable=True)

    status = db.Column(db.String(25), nullable=False, default="pending", index=True)
    priority = db.Column(db.String(20), nullable=False, default="normal", index=True)  # 'normal', 'high', 'urgent'
    qr_token = db.Column(db.String(32), nullable=True, index=True)
    qr_verified = db.Column(db.Boolean, nullable=False, default=False)
    qr_verified_at = db.Column(db.DateTime, nullable=True)
    completion_pin = db.Column(db.String(8), nullable=True)
    pin_verified = db.Column(db.Boolean, nullable=False, default=False)
    proof_lat = db.Column(db.Float, nullable=True)
    proof_lng = db.Column(db.Float, nullable=True)
    distance_from_target_m = db.Column(db.Float, nullable=True)
    provenance = db.Column(db.String(20), nullable=False, default="USER_SUBMITTED")
    # Lifecycle: 'pending' -> 'assigned' -> 'accepted' -> 'in_progress' -> 'completed' | 'missed' | 'cancelled'
    completion_photo = db.Column(db.String(255), nullable=True)
    completion_notes = db.Column(db.Text, nullable=True)
    proof_sha256 = db.Column(db.String(64), nullable=True)
    proof_phash = db.Column(db.String(32), nullable=True)
    proof_authenticity_score = db.Column(db.Float, nullable=True)
    proof_authenticity_label = db.Column(db.String(40), nullable=True)
    proof_authenticity_reasons = db.Column(db.Text, nullable=True)
    proof_predicted_category = db.Column(db.String(50), nullable=True)
    needs_admin_review = db.Column(db.Boolean, default=False, nullable=False, index=True)

    accepted_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    citizen = db.relationship("User", foreign_keys=[citizen_id], backref=db.backref("pickup_requests", lazy="dynamic"))
    staff = db.relationship("User", foreign_keys=[staff_id], backref=db.backref("assigned_pickups", lazy="dynamic"))
    zone = db.relationship("Zone", backref=db.backref("pickup_requests", lazy="dynamic"))

    @property
    def can_cancel(self) -> bool:
        return self.status in ("pending", "assigned")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "request_code": self.request_code,
            "citizen_id": self.citizen_id,
            "citizen_name": self.citizen.full_name if self.citizen else None,
            "staff_id": self.staff_id,
            "staff_name": self.staff.full_name if self.staff else "Unassigned",
            "zone_id": self.zone_id,
            "zone_name": self.zone.name if self.zone else None,
            "waste_category": self.waste_category,
            "estimated_weight_kg": round(self.estimated_weight_kg, 2) if self.estimated_weight_kg is not None else 0.0,
            "actual_weight_kg": round(self.actual_weight_kg, 2) if self.actual_weight_kg is not None else None,
            "address": self.address,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "preferred_date": self.preferred_date.isoformat() if self.preferred_date else None,
            "notes": self.notes,
            "status": self.status,
            "priority": self.priority,
            "qr_token": self.qr_token,
            "qr_verified": self.qr_verified,
            "qr_verified_at": self.qr_verified_at.isoformat() if self.qr_verified_at else None,
            "completion_pin": self.completion_pin,
            "pin_verified": self.pin_verified,
            "proof_lat": self.proof_lat,
            "proof_lng": self.proof_lng,
            "distance_from_target_m": round(self.distance_from_target_m, 1) if self.distance_from_target_m is not None else None,
            "authenticity_score": self.proof_authenticity_score,
            "authenticity_label": self.proof_authenticity_label,
            "predicted_waste_class": self.proof_predicted_category,
            "needs_admin_review": self.needs_admin_review,
            "completion_photo": self.completion_photo,
            "completion_notes": self.completion_notes,
            "accepted_at": self.accepted_at.isoformat() if self.accepted_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "cancelled_at": self.cancelled_at.isoformat() if self.cancelled_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<PickupRequest {self.request_code} [{self.status}]>"
