from datetime import datetime
from flask import Blueprint, jsonify, current_app
from sqlalchemy import text
from app.models import db, User, Bin, Zone, Alert

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")


@api_bp.route("/health", methods=["GET"])
def health_check():
    """Health check endpoint testing application and database status."""
    db_status = "disconnected"
    stats = {}
    
    try:
        # Check SQLite connectivity
        db.session.execute(text("SELECT 1"))
        db_status = "connected"
        
        # Gather live counts from SQLite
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
            "error_detail": str(exc),
            "timestamp": datetime.utcnow().isoformat(),
        }), 503

    return jsonify({
        "status": "healthy",
        "service": "ECO-SMART AI Waste Management Engine",
        "version": "1.0.0",
        "environment": current_app.config.get("ENV", "development"),
        "database": {
            "status": db_status,
            "engine": "SQLite",
            "stats": stats,
        },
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
