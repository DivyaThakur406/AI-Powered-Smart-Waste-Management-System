import secrets
from datetime import datetime
from pathlib import Path
from flask import current_app, request
from werkzeug.utils import secure_filename
from app.models import db, User, PickupRequest, Notification, AuditLog, Zone


ALLOWED_PHOTO_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


class AuditService:
    """Centralized immutable audit logging for administrative & operational actions."""

    @staticmethod
    def log(actor, action: str, target_type: str = None, target_id: str = None, details: str = None):
        try:
            entry = AuditLog(
                actor_id=actor.id if actor else None,
                actor_username=actor.username if actor else "system",
                actor_role=actor.role if actor else "system",
                action=action,
                target_type=target_type,
                target_id=str(target_id) if target_id is not None else None,
                details=details,
                ip_address=request.remote_addr if request else None,
            )
            db.session.add(entry)
            db.session.commit()
            return entry
        except Exception:
            db.session.rollback()
            return None


class NotificationService:
    """Role- and user-targeted notification helpers."""

    @staticmethod
    def notify_user(user_id: int, title: str, message: str, category: str = "system", link: str = None):
        if not user_id:
            return None
        notif = Notification(
            user_id=user_id,
            title=title[:150],
            message=message,
            category=category,
            link=link,
            is_read=False,
        )
        db.session.add(notif)
        return notif

    @staticmethod
    def notify_admins(title: str, message: str, category: str = "system", link: str = None):
        admins = User.query.filter_by(role="admin", is_active=True).all()
        for adm in admins:
            NotificationService.notify_user(adm.id, title, message, category=category, link=link)


class PickupService:
    """Business logic for Citizen-scheduled waste pickups and Staff fulfillment."""

    @staticmethod
    def _save_completion_photo(file_storage) -> str:
        if not file_storage or not file_storage.filename:
            return None
        ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
        if ext not in ALLOWED_PHOTO_EXTENSIONS:
            raise ValueError("Invalid photo format. Allowed formats: PNG, JPG, JPEG, WEBP.")
        upload_dir = current_app.config.get("COLLECTION_UPLOADS")
        if not upload_dir:
            upload_dir = Path(current_app.config["UPLOAD_FOLDER"]) / "collections"
        upload_dir.mkdir(parents=True, exist_ok=True)
        safe_name = secure_filename(file_storage.filename)
        filename = f"col_{int(datetime.utcnow().timestamp())}_{secrets.token_hex(4)}_{safe_name}"
        file_storage.save(upload_dir / filename)
        return filename

    @staticmethod
    def create_citizen_pickup(citizen: User, data: dict) -> PickupRequest:
        address = (data.get("address") or "").strip()
        if len(address) < 4:
            raise ValueError("Please provide a valid pickup street address (at least 4 characters).")

        waste_category = (data.get("waste_category") or "recyclable").strip().lower()
        if waste_category not in ("organic", "recyclable", "hazardous", "e_waste", "general", "plastic", "paper", "metal", "glass", "cardboard"):
            raise ValueError("Invalid waste category selected.")

        try:
            est_weight = float(data.get("estimated_weight_kg") or 5.0)
        except (TypeError, ValueError):
            raise ValueError("Estimated weight must be a valid number.")
        if est_weight <= 0 or est_weight > 2000:
            raise ValueError("Estimated weight must be between 0.1 and 2000 kg.")

        zone_id = data.get("zone_id")
        if zone_id:
            zone = db.session.get(Zone, int(zone_id))
            if not zone:
                raise ValueError("Selected municipal zone was not found.")
        else:
            zone_id = citizen.zone_id

        lat = data.get("latitude")
        lng = data.get("longitude")
        lat_val = float(lat) if lat not in (None, "") else None
        lng_val = float(lng) if lng not in (None, "") else None
        if lat_val is not None and (lat_val < -90 or lat_val > 90):
            raise ValueError("Latitude must be between -90 and 90.")
        if lng_val is not None and (lng_val < -180 or lng_val > 180):
            raise ValueError("Longitude must be between -180 and 180.")

        pref_str = (data.get("preferred_date") or "").strip()
        if pref_str:
            try:
                pref_dt = datetime.strptime(pref_str, "%Y-%m-%dT%H:%M")
            except ValueError:
                try:
                    pref_dt = datetime.strptime(pref_str, "%Y-%m-%d")
                except ValueError:
                    raise ValueError("Invalid preferred pickup date format.")
        else:
            pref_dt = datetime.utcnow()

        code = f"REQ-{int(datetime.utcnow().timestamp()) % 100000:05d}-{secrets.token_hex(2).upper()}"
        qr_token = f"ECOQR-{secrets.token_hex(4).upper()}"
        completion_pin = f"{secrets.randbelow(9000) + 1000}"
        req = PickupRequest(
            request_code=code,
            citizen_id=citizen.id,
            zone_id=int(zone_id) if zone_id else None,
            waste_category=waste_category,
            estimated_weight_kg=est_weight,
            address=address,
            latitude=lat_val,
            longitude=lng_val,
            preferred_date=pref_dt,
            notes=(data.get("notes") or "").strip() or None,
            status="pending",
            priority="normal",
            qr_token=qr_token,
            completion_pin=completion_pin,
        )
        db.session.add(req)
        db.session.flush()

        NotificationService.notify_user(
            citizen.id,
            "Pickup Request Scheduled",
            f"Your waste pickup {req.request_code} ({waste_category.title()}, ~{est_weight:.1f} kg) is pending dispatch.",
            category="pickup",
            link="/citizen/dashboard",
        )
        NotificationService.notify_admins(
            "New Citizen Pickup Request",
            f"{citizen.full_name} scheduled {req.request_code} ({waste_category}) at {address}.",
            category="pickup",
            link="/admin/dashboard",
        )
        db.session.commit()
        AuditService.log(citizen, "create_pickup_request", "pickup_request", req.id, f"{req.request_code} at {address}")
        return req

    @staticmethod
    def assign_staff(admin_user: User, pickup_id: int, staff_id: int, priority: str = "normal") -> PickupRequest:
        req = db.session.get(PickupRequest, pickup_id)
        if not req:
            raise ValueError("Pickup request not found.")
        if req.status in ("completed", "cancelled"):
            raise ValueError(f"Cannot assign a pickup that is already {req.status}.")

        staff = db.session.get(User, int(staff_id))
        if not staff or staff.role != "staff" or not staff.is_active:
            raise ValueError("Selected user is not an active Sanitation Staff member.")

        req.staff_id = staff.id
        req.status = "assigned"
        if priority in ("normal", "high", "urgent"):
            req.priority = priority
        if not req.qr_token:
            req.qr_token = f"ECOQR-{secrets.token_hex(4).upper()}"
        if not req.completion_pin:
            req.completion_pin = f"{secrets.randbelow(9000) + 1000}"
        NotificationService.notify_user(
            staff.id,
            "New Collection Task Assigned",
            f"Admin assigned pickup {req.request_code} ({req.waste_category.title()}) at {req.address}.",
            category="task",
            link="/staff/dashboard",
        )
        NotificationService.notify_user(
            req.citizen_id,
            "Collection Staff Assigned",
            f"{staff.full_name} has been assigned to your pickup {req.request_code}.",
            category="pickup",
            link="/citizen/dashboard",
        )
        db.session.commit()
        AuditService.log(admin_user, "assign_pickup_staff", "pickup_request", req.id, f"Assigned {req.request_code} to {staff.username}")
        return req

    @staticmethod
    def update_staff_status(staff_user: User, pickup_id: int, new_status: str, actual_weight=None, notes: str = None, photo_file=None) -> PickupRequest:
        req = db.session.get(PickupRequest, pickup_id)
        if not req:
            raise ValueError("Pickup request not found.")
        if req.staff_id != staff_user.id:
            raise PermissionError("You are only authorized to update tasks assigned to you.")
        if req.status in ("completed", "cancelled"):
            raise ValueError(f"Pickup {req.request_code} is already {req.status}.")

        if new_status == "accepted":
            req.status = "accepted"
            req.accepted_at = datetime.utcnow()
            NotificationService.notify_user(
                req.citizen_id,
                "Pickup Accepted by Collector",
                f"Sanitation officer {staff_user.full_name} accepted your pickup {req.request_code}.",
                category="pickup",
                link="/citizen/dashboard",
            )
        elif new_status == "in_progress":
            req.status = "in_progress"
            if not req.accepted_at:
                req.accepted_at = datetime.utcnow()
            NotificationService.notify_user(
                req.citizen_id,
                "Collector En Route",
                f"{staff_user.full_name} is on the way for pickup {req.request_code}.",
                category="pickup",
                link="/citizen/dashboard",
            )
        elif new_status == "completed":
            weight_val = float(actual_weight) if actual_weight not in (None, "") else req.estimated_weight_kg
            if weight_val <= 0 or weight_val > 2000:
                raise ValueError("Collected weight must be between 0.1 and 2000 kg.")
            photo_name = PickupService._save_completion_photo(photo_file) if photo_file and photo_file.filename else None
            req.status = "completed"
            req.actual_weight_kg = weight_val
            req.completion_notes = (notes or "").strip() or None
            if photo_name:
                req.completion_photo = photo_name
            req.completed_at = datetime.utcnow()
            if req.citizen:
                req.citizen.eco_points = (req.citizen.eco_points or 0) + 25
            NotificationService.notify_user(
                req.citizen_id,
                "Waste Collection Completed",
                f"Pickup {req.request_code} completed ({weight_val:.1f} kg collected). Thank you for recycling!",
                category="pickup",
                link="/citizen/dashboard",
            )
            NotificationService.notify_admins(
                "Pickup Completed",
                f"{staff_user.full_name} completed {req.request_code} ({weight_val:.1f} kg).",
                category="task",
                link="/admin/dashboard",
            )
        elif new_status == "missed":
            reason = (notes or "").strip()
            if len(reason) < 3:
                raise ValueError("Please provide a brief reason for reporting a missed pickup.")
            req.status = "missed"
            req.completion_notes = reason
            NotificationService.notify_user(
                req.citizen_id,
                "Pickup Missed / Reschedule Needed",
                f"Staff reported an issue with {req.request_code}: {reason}",
                category="pickup",
                link="/citizen/dashboard",
            )
            NotificationService.notify_admins(
                "Missed Pickup Reported",
                f"{staff_user.full_name} marked {req.request_code} as missed: {reason}",
                category="task",
                link="/admin/dashboard",
            )
        else:
            raise ValueError("Invalid status transition.")

        db.session.commit()
        AuditService.log(staff_user, f"staff_pickup_{new_status}", "pickup_request", req.id, f"{req.request_code} -> {new_status}")
        return req

    @staticmethod
    def cancel_by_citizen(citizen: User, pickup_id: int) -> PickupRequest:
        req = db.session.get(PickupRequest, pickup_id)
        if not req:
            raise ValueError("Pickup request not found.")
        if req.citizen_id != citizen.id:
            raise PermissionError("You can only cancel your own pickup requests.")
        if not req.can_cancel:
            raise ValueError(f"Cannot cancel pickup {req.request_code} because it is already {req.status}.")

        req.status = "cancelled"
        req.cancelled_at = datetime.utcnow()
        if req.staff_id:
            NotificationService.notify_user(
                req.staff_id,
                "Assigned Pickup Cancelled",
                f"Citizen cancelled pickup {req.request_code} ({req.address}).",
                category="task",
                link="/staff/dashboard",
            )
        db.session.commit()
        AuditService.log(citizen, "cancel_pickup_request", "pickup_request", req.id, f"Cancelled {req.request_code}")
        return req
