from datetime import datetime
from app.models import db


class ClassificationLog(db.Model):
    """Audit log of AI waste classification inferences and citizen feedback."""
    __tablename__ = "classification_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    image_filename = db.Column(db.String(255), nullable=False)
    predicted_category = db.Column(db.String(50), nullable=False, index=True)  # 'organic', 'recyclable', 'hazardous', 'general'
    confidence_score = db.Column(db.Float, nullable=False)                     # 0.0 to 1.0
    recommended_bin_type = db.Column(db.String(50), nullable=False)
    feedback_is_correct = db.Column(db.Boolean, nullable=True)                 # Optional ground-truth feedback
    user_notes = db.Column(db.Text, nullable=True)
    image_sha256 = db.Column(db.String(64), nullable=True, index=True)
    image_phash = db.Column(db.String(32), nullable=True, index=True)
    authenticity_score = db.Column(db.Float, nullable=True)
    authenticity_label = db.Column(db.String(40), nullable=True, index=True)
    authenticity_reasons = db.Column(db.Text, nullable=True)
    needs_admin_review = db.Column(db.Boolean, default=False, nullable=False, index=True)
    capture_latitude = db.Column(db.Float, nullable=True)
    capture_longitude = db.Column(db.Float, nullable=True)
    capture_timestamp = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    # Relationships
    user = db.relationship("User", back_populates="classification_logs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "username": self.user.username if self.user else "Guest/Citizen",
            "image_filename": self.image_filename,
            "predicted_category": self.predicted_category,
            "confidence_score": round(self.confidence_score * 100, 1),
            "recommended_bin_type": self.recommended_bin_type,
            "feedback_is_correct": self.feedback_is_correct,
            "user_notes": self.user_notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def __repr__(self) -> str:
        return f"<ClassificationLog #{self.id} -> {self.predicted_category} ({self.confidence_score:.2f})>"
