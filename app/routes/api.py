import os
import json
from datetime import datetime
from flask import Blueprint, jsonify, request, current_app
from flask_login import login_required, current_user
from sqlalchemy import text
from app.models import db, User, Bin, Zone, Alert, FillReading, PickupRequest, Notification, AuditLog, WasteCategory
from app.services.bin_service import BinService
from app.services.ai_service import AIService
from app.services.stats_service import StatsService
from app.services.portal_service import PickupService
from app.utils.decorators import admin_required, staff_only_required, citizen_required
from app.utils.rate_limiter import rate_limit

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")


@api_bp.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint testing application and database status."""
    db_status = "disconnected"
    stats = {}
    db_uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    db_engine = "PostgreSQL" if "postgres" in db_uri else "SQLite"
    env_name = current_app.config.get("ENV_NAME", os.getenv("FLASK_ENV", "development"))

    try:
        # Check database connectivity
        db.session.execute(text("SELECT 1"))
        db_status = "connected"
        
        # Gather live counts from database
        stats = {
            "users": User.query.count(),
            "zones": Zone.query.count(),
            "bins": Bin.query.count(),
            "active_alerts": Alert.query.filter(Alert.status.in_(["open", "acknowledged"])).count(),
        }
    except Exception as exc:
        current_app.logger.error(f"Health check database failure: {exc}")
        return jsonify({
            "status": "degraded",
            "database": "error",
            "error_detail": "Database connectivity error",
            "timestamp": datetime.utcnow().isoformat(),
        }), 503

    return jsonify({
        "status": "healthy",
        "service": "ECO-SMART AI Waste Management Engine",
        "version": "1.0.0",
        "environment": env_name,
        "database": {
            "status": db_status,
            "engine": db_engine,
            "stats": stats,
        },
        "ai_engine": AIService.get_runtime_info(),
        "timestamp": datetime.utcnow().isoformat(),
    }), 200


@api_bp.route("/bins/summary", methods=["GET"])
def bins_summary():
    """Quick summary of bin telemetry for dashboard telemetry."""
    try:
        total = Bin.query.count()
        overflow = Bin.query.filter(Bin.current_fill_level >= 85.0).count()
        near_full = Bin.query.filter(Bin.current_fill_level >= 70.0, Bin.current_fill_level < 85.0).count()
        normal = total - (overflow + near_full)

        return jsonify({
            "total_bins": total,
            "overflow_bins": overflow,
            "near_full_bins": near_full,
            "normal_bins": max(0, normal),
            "timestamp": datetime.utcnow().isoformat(),
        }), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/alerts", methods=["GET"])
def api_alerts_list():
    """List operational alerts with optional status, severity, and limit filtering."""
    from flask import request
    status = request.args.get("status")
    severity = request.args.get("severity")
    limit = request.args.get("limit", default=50, type=int)

    query = Alert.query
    if status and status != "all":
        query = query.filter_by(status=status)
    if severity:
        query = query.filter_by(severity=severity)

    alerts = query.order_by(Alert.triggered_at.desc()).limit(limit).all()
    return jsonify({
        "count": len(alerts),
        "alerts": [a.to_dict() for a in alerts],
        "timestamp": datetime.utcnow().isoformat()
    }), 200


@api_bp.route("/alerts/<int:alert_id>", methods=["GET"])
def api_alert_detail(alert_id):
    """Retrieve full diagnostic detail for an alert."""
    alert = Alert.query.get_or_404(alert_id)
    return jsonify(alert.to_dict()), 200


@api_bp.route("/stats/overview", methods=["GET"])
def api_stats_overview():
    """System-wide operational overview statistics for external monitors and dashboards."""
    try:
        total_bins = Bin.query.count()
        overflow = Bin.query.filter(Bin.current_fill_level >= 85.0).count()
        near_full = Bin.query.filter(Bin.current_fill_level >= 70.0, Bin.current_fill_level < 85.0).count()
        normal = max(0, total_bins - overflow - near_full)
        open_alerts = Alert.query.filter(Alert.status.in_(["open", "acknowledged"])).count()
        critical_alerts = Alert.query.filter_by(severity="critical", status="open").count()

        return jsonify({
            "status": "online",
            "fleet": {
                "total_bins": total_bins,
                "normal": normal,
                "near_full": near_full,
                "overflow": overflow,
            },
            "alerts": {
                "active_total": open_alerts,
                "critical": critical_alerts,
            },
            "timestamp": datetime.utcnow().isoformat()
        }), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/bins", methods=["GET"])
def api_bins_list():
    """Retrieve all smart bins with telemetry data."""
    zone_id = request.args.get("zone_id", type=int)
    waste_type = request.args.get("waste_type")
    status = request.args.get("status")

    bins = BinService.get_all_bins(zone_id=zone_id, waste_type=waste_type, status=status)
    return jsonify({
        "count": len(bins),
        "bins": [b.to_dict() for b in bins],
        "timestamp": datetime.utcnow().isoformat()
    }), 200


@api_bp.route("/bins/<int:bin_id>", methods=["GET"])
def api_bin_detail(bin_id):
    """Retrieve telemetry detail and historical sensor readings for a single bin."""
    smart_bin = Bin.query.get_or_404(bin_id)
    readings = smart_bin.readings.limit(10).all()
    data = smart_bin.to_dict()
    data["recent_readings"] = [r.to_dict() for r in readings]
    return jsonify(data), 200


@api_bp.route("/bins/<int:bin_id>/telemetry", methods=["POST"])
def api_bin_telemetry_post(bin_id):
    """Receive live telemetry reading from smart bin IoT sensor node or authorized staff."""
    iot_api_key = os.getenv("IOT_API_KEY", "").strip()
    provided_key = request.headers.get("X-API-Key", "").strip()

    is_authorized_iot = bool(iot_api_key and provided_key == iot_api_key)
    is_authorized_staff = bool(current_user.is_authenticated and current_user.role in ["admin", "staff"])

    if not is_authorized_iot and not is_authorized_staff:
        return jsonify({
            "error": "Unauthorized",
            "message": "Staff authentication or valid X-API-Key required to post telemetry.",
            "status_code": 401
        }), 401

    smart_bin = Bin.query.get_or_404(bin_id)
    payload = request.get_json(silent=True) or request.form

    fill_level = payload.get("fill_level")
    battery_level = payload.get("battery_level")
    source = payload.get("source", "iot_sensor")

    if fill_level is None:
        return jsonify({"error": "Missing 'fill_level' in telemetry payload"}), 400

    try:
        fill_val = float(fill_level)
        bat_val = float(battery_level) if battery_level is not None else smart_bin.battery_level
        smart_bin = BinService.update_fill_telemetry(smart_bin.id, fill_val, bat_val, source=source)

        return jsonify({
            "success": True,
            "message": f"Telemetry processed for bin {smart_bin.bin_code}",
            "bin": smart_bin.to_dict()
        }), 200
    except Exception as exc:
        db.session.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/classify", methods=["POST"])
@login_required
@rate_limit(max_requests=30, window_seconds=60, methods=("POST",))
def api_classify_waste():
    """REST endpoint for AI waste image classification."""
    file = request.files.get("image")
    notes = request.form.get("notes", "")
    if not file:
        return jsonify({"error": "No image file provided"}), 400
    try:
        res = AIService.classify_image(file, user_id=current_user.id, notes=notes)
        return jsonify({"success": True, "data": res}), 200
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# -----------------------------------------------------------------------------
# ROLE-PROTECTED PORTAL APIS (ADMIN, CITIZEN, STAFF)
# -----------------------------------------------------------------------------

@api_bp.route("/admin/overview", methods=["GET"])
@admin_required
def api_admin_overview():
    """Admin-only operational metrics API."""
    stats = StatsService.get_admin_dashboard_stats()
    return jsonify({
        "total_bins": stats["total_bins"],
        "total_citizens": stats["total_citizens"],
        "total_active_staff": stats["total_active_staff"],
        "total_waste_collected_kg": stats["total_waste_collected_kg"],
        "pending_pickups_count": stats["pending_pickups_count"],
        "assigned_pickups_count": stats["assigned_pickups_count"],
        "completed_pickups_count": stats["completed_pickups_count"],
        "category_distribution": stats["category_distribution"],
    }), 200


@api_bp.route("/admin/pickups", methods=["GET"])
@admin_required
def api_admin_pickups():
    """Admin-only list of all citizen waste pickup requests."""
    pickups = PickupRequest.query.order_by(PickupRequest.created_at.desc()).limit(50).all()
    return jsonify({"count": len(pickups), "pickups": [p.to_dict() for p in pickups]}), 200


@api_bp.route("/admin/pickups/<int:pickup_id>/assign", methods=["POST"])
@admin_required
def api_admin_assign_pickup(pickup_id):
    """Admin assigns a citizen pickup request to an active staff member."""
    payload = request.get_json(silent=True) or request.form
    staff_id = payload.get("staff_id")
    if not staff_id:
        return jsonify({"error": "staff_id is required"}), 400
    try:
        req = PickupService.assign_staff(current_user, pickup_id, int(staff_id))
        return jsonify({"success": True, "pickup": req.to_dict()}), 200
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400


@api_bp.route("/admin/audit-logs", methods=["GET"])
@admin_required
def api_admin_audit_logs():
    """Admin-only audit log feed."""
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    return jsonify({"count": len(logs), "audit_logs": [l.to_dict() for l in logs]}), 200


@api_bp.route("/citizen/dashboard", methods=["GET"])
@citizen_required
def api_citizen_dashboard():
    """Citizen-only personal stats, recycling impact, and pickup requests."""
    data = StatsService.get_citizen_dashboard_stats(current_user)
    return jsonify({
        "total_scans": data["total_scans"],
        "diverted_kg": data["diverted_kg"],
        "co2_saved_kg": data["co2_saved_kg"],
        "completed_pickups_count": data["completed_pickups_count"],
        "scan_breakdown": data["scan_breakdown"],
        "pickups": [p.to_dict() for p in data["my_pickups"]],
    }), 200


@api_bp.route("/citizen/pickups", methods=["GET", "POST"])
@citizen_required
def api_citizen_pickups():
    """Citizen-only endpoint to list or schedule personal waste pickups."""
    if request.method == "GET":
        reqs = PickupRequest.query.filter_by(citizen_id=current_user.id).order_by(PickupRequest.created_at.desc()).all()
        return jsonify({"count": len(reqs), "pickups": [r.to_dict() for r in reqs]}), 200

    payload = request.get_json(silent=True) or request.form
    try:
        req = PickupService.create_citizen_pickup(current_user, payload)
        return jsonify({"success": True, "pickup": req.to_dict()}), 201
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400


@api_bp.route("/citizen/pickups/<int:pickup_id>/cancel", methods=["POST"])
@citizen_required
def api_citizen_cancel_pickup(pickup_id):
    """Citizen cancels an eligible personal pickup request."""
    try:
        req = PickupService.cancel_by_citizen(current_user, pickup_id)
        return jsonify({"success": True, "pickup": req.to_dict()}), 200
    except PermissionError as pe:
        return jsonify({"error": str(pe)}), 403
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400


@api_bp.route("/staff/tasks", methods=["GET"])
@staff_only_required
def api_staff_tasks():
    """Staff-only endpoint returning assigned pickups and daily/monthly work stats."""
    data = StatsService.get_staff_dashboard_stats(current_user)
    return jsonify({
        "daily_stats": data["daily_stats"],
        "monthly_stats": data["monthly_stats"],
        "pending_pickups": [p.to_dict() for p in data["pending_pickups"]],
        "accepted_pickups": [p.to_dict() for p in data["accepted_pickups"]],
        "completed_pickups": [p.to_dict() for p in data["completed_pickups"]],
    }), 200


@api_bp.route("/staff/dispatches", methods=["GET"])
@staff_only_required
def api_staff_dispatches():
    """Staff-only API returning assigned or unassigned zone CollectionRecord dispatches."""
    from sqlalchemy import func
    from app.models import CollectionRecord
    status_filter = (request.args.get("status") or "all").strip().lower()
    status_aliases = {
        "scheduled": ("scheduled", "pending", "assigned"),
        "in_progress": ("in_progress", "accepted"),
        "completed": ("completed",),
    }
    query = (
        CollectionRecord.query
        .outerjoin(Bin, CollectionRecord.bin_id == Bin.id)
        .outerjoin(Zone, Bin.zone_id == Zone.id)
    )
    if status_filter != "all":
        allowed = status_aliases.get(status_filter, (status_filter,))
        query = query.filter(func.lower(CollectionRecord.status).in_(allowed))

    if current_user.zone_id and current_user.zone:
        norm_zone = current_user.zone.name.strip().lower()
        query = query.filter(
            (CollectionRecord.staff_id == current_user.id)
            | (
                (CollectionRecord.staff_id.is_(None))
                & ((Bin.zone_id == current_user.zone_id) | (func.lower(func.trim(Zone.name)) == norm_zone))
            )
        )
    elif current_user.zone_id:
        query = query.filter(
            (CollectionRecord.staff_id == current_user.id)
            | ((CollectionRecord.staff_id.is_(None)) & (Bin.zone_id == current_user.zone_id))
        )
    else:
        query = query.filter(
            (CollectionRecord.staff_id == current_user.id) | (CollectionRecord.staff_id.is_(None))
        )
    records = query.order_by(CollectionRecord.scheduled_date.desc()).all()
    return jsonify({"count": len(records), "dispatches": [r.to_dict() for r in records]}), 200


@api_bp.route("/staff/tasks/<int:pickup_id>/status", methods=["POST"])
@staff_only_required
def api_staff_update_task_status(pickup_id):
    """Staff updates status (accepted, in_progress, completed) of an assigned pickup."""
    payload = request.get_json(silent=True) or request.form
    new_status = (payload.get("status") or "").strip().lower()
    try:
        req = PickupService.update_staff_status(
            current_user,
            pickup_id,
            new_status,
            actual_weight=payload.get("actual_weight_kg"),
            notes=payload.get("completion_notes"),
            photo_file=request.files.get("completion_photo"),
        )
        return jsonify({"success": True, "pickup": req.to_dict()}), 200
    except PermissionError as pe:
        return jsonify({"error": str(pe)}), 403
    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400


@api_bp.route("/notifications", methods=["GET"])
@login_required
def api_user_notifications():
    """Authenticated user's own notifications."""
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(30).all()
    return jsonify({
        "unread_count": sum(1 for n in items if not n.is_read),
        "notifications": [n.to_dict() for n in items],
    }), 200


@api_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def api_notifications_read_all():
    """Mark all notifications for the current user as read."""
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return jsonify({"success": True}), 200


@api_bp.route("/waste-categories", methods=["GET"])
def api_waste_categories():
    """Return reference waste categories, segregation rules, and provenance labels."""
    cats = WasteCategory.query.order_by(WasteCategory.id.asc()).all()
    return jsonify({"count": len(cats), "categories": [c.to_dict() for c in cats]}), 200
