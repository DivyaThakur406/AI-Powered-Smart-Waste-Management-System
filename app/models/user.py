from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app.models import db


class User(UserMixin, db.Model):
    """User account model supporting multi-role authentication (Admin, Staff, Citizen)."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    role = db.Column(db.String(20), nullable=False, default="citizen", index=True)  # 'admin', 'staff', 'citizen'
    zone_id = db.Column(db.Integer, db.ForeignKey("zones.id", ondelete="SET NULL"), nullable=True)
    eco_points = db.Column(db.Integer, default=0, nullable=False)
    shift_status = db.Column(db.String(20), default="on_duty", nullable=False)  # 'on_duty', 'on_break', 'off_duty'
    last_lat = db.Column(db.Float, nullable=True)
    last_lng = db.Column(db.Float, nullable=True)
    last_gps_at = db.Column(db.DateTime, nullable=True)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    # Relationships
    zone = db.relationship("Zone", back_populates="users")
    resolved_alerts = db.relationship("Alert", back_populates="resolved_by", foreign_keys="Alert.resolved_by_id")
    collections = db.relationship("CollectionRecord", back_populates="staff", foreign_keys="CollectionRecord.staff_id")
    reports = db.relationship("Report", back_populates="user", foreign_keys="Report.user_id")
    classification_logs = db.relationship("ClassificationLog", back_populates="user", foreign_keys="ClassificationLog.user_id")

    def set_password(self, password: str) -> None:
        """Hash and store password using Werkzeug's secure hash."""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Verify given password against stored hash."""
        if not self.password_hash or not password:
            return False
        return check_password_hash(self.password_hash, password)

    @staticmethod
    def validate_username(username: str):
        """Validate username constraints (3-30 chars, alphanumeric + underscores)."""
        import re
        if not username or len(username.strip()) < 3:
            return False, "Username must be at least 3 characters long."
        if len(username) > 30:
            return False, "Username cannot exceed 30 characters."
        if not re.match(r"^[a-zA-Z0-9_.-]+$", username):
            return False, "Username may only contain alphanumeric characters, underscores, and hyphens."
        return True, ""

    @staticmethod
    def validate_email(email: str):
        """Validate email format."""
        import re
        if not email or "@" not in email or "." not in email:
            return False, "Please enter a valid email address."
        pattern = r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$"
        if not re.match(pattern, email.strip()):
            return False, "Invalid email address format."
        return True, ""

    @staticmethod
    def validate_password(password: str):
        """Enforce password strength policy (minimum 8 chars with letter and number)."""
        if not password or len(password) < 8:
            return False, "Password must be at least 8 characters in length."
        if not any(c.isalpha() for c in password):
            return False, "Password must include at least one alphabetical letter."
        if not any(c.isdigit() for c in password):
            return False, "Password must include at least one numeric digit."
        return True, ""

    @staticmethod
    def validate_phone(phone: str):
        """Validate contact phone number if provided."""
        import re
        if not phone or not phone.strip():
            return True, ""
        clean = phone.strip()
        if len(clean) < 7 or len(clean) > 20:
            return False, "Contact phone number must be between 7 and 20 characters."
        if not re.match(r"^[\d\+\-\(\)\s\.]+$", clean):
            return False, "Contact phone number contains invalid characters (digits, spaces, +, -, () only)."
        return True, ""


    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def is_staff(self) -> bool:
        return self.role == "staff"

    @property
    def is_citizen(self) -> bool:
        return self.role == "citizen"

    def to_dict(self) -> dict:
        """Serialize user object without sensitive fields."""
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "full_name": self.full_name,
            "phone": self.phone,
            "address": self.address,
            "role": self.role,
            "zone_id": self.zone_id,
            "zone_name": self.zone.name if self.zone else None,
            "eco_points": self.eco_points,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def __repr__(self) -> str:
        return f"<User {self.username} [{self.role}]>"
