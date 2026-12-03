import os
import json
from datetime import datetime
from flask import Blueprint, jsonify, request, current_app
from flask_login import login_required, current_user
from sqlalchemy import text
from app.models import db, User, Bin, Zone, Alert, FillReading
from app.services.bin_service import BinService
from app.services.ai_service import AIService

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
