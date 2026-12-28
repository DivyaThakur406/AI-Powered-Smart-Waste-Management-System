import csv
import io
from pathlib import Path
from datetime import datetime, timedelta
from PIL import Image
from sqlalchemy import case, func, or_
from sqlalchemy.orm import joinedload
from flask import (
    Blueprint,
    render_template,
    redirect,
    url_for,
    request,
    flash,
    jsonify,
    Response,
    send_from_directory,
    current_app,
)
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename

from app.models import (
    db,
    User,
    Zone,
    Bin,
    FillReading,
    Alert,
    ClassificationLog,
    CollectionRecord,
    Report,
    PickupRequest,
    Notification,
    AuditLog,
)
from app.services.ai_service import AIService
from app.services.authenticity_service import verify_image_authenticity
from app.services.bin_service import BinService
from app.services.ml_analytics_service import MLAnalyticsService
from app.services.stats_service import StatsService
from app.services.portal_service import PickupService, NotificationService, AuditService
from app.utils.decorators import admin_required, staff_required, staff_only_required, citizen_required, role_required

views_bp = Blueprint("views", __name__)


# -----------------------------------------------------------------------------
# 0. ROOT & DASHBOARD ROUTER
# -----------------------------------------------------------------------------

@views_bp.route("/")
def index():
    """Public landing page with live DB counts; authenticated users can still jump to their dashboard."""
    if current_user.is_authenticated and not request.args.get("landing"):
        return redirect(url_for("views.dashboard"))
    landing_stats = {
        "citizens": User.query.filter_by(role="citizen").count(),
        "bins": Bin.query.count(),
        "classifications": ClassificationLog.query.count(),
        "zones": Zone.query.count(),
    }
    return render_template("landing.html", stats=landing_stats)


@views_bp.route("/dashboard")
@login_required
def dashboard():
    """Direct user to the appropriate role-based dashboard."""
    if current_user.is_admin:
        return redirect(url_for("views.admin_dashboard"))
    elif current_user.is_staff:
        return redirect(url_for("views.staff_dashboard"))
    else:
        return redirect(url_for("views.citizen_dashboard"))


# -----------------------------------------------------------------------------
# 1. ADMIN DASHBOARD
# -----------------------------------------------------------------------------

@views_bp.route("/admin/dashboard")
@admin_required
def admin_dashboard():
    """Admin Overview Dashboard with live metrics, 3 Chart.js graphs, activity and alerts."""
    stats = StatsService.get_admin_dashboard_stats()
    return render_template("admin/dashboard.html", stats=stats, page_title="Admin Overview")


# -----------------------------------------------------------------------------
# 2. STAFF DASHBOARD
# -----------------------------------------------------------------------------

@views_bp.route("/staff/dashboard")
@staff_only_required
def staff_dashboard():
    """Sanitation Staff Dashboard with assigned collections, pickups, GPS nav, and daily/monthly stats."""
    staff_data = StatsService.get_staff_dashboard_stats(current_user)
    return render_template("staff/dashboard.html", data=staff_data, page_title="Sanitation Staff Portal")


# -----------------------------------------------------------------------------
# 3. CITIZEN DASHBOARD
# -----------------------------------------------------------------------------

@views_bp.route("/citizen/dashboard")
@citizen_required
def citizen_dashboard():
    """Citizen Dashboard with AI Scanner, pickup scheduling, recycling stats, and notifications."""
    citizen_data = StatsService.get_citizen_dashboard_stats(current_user)
    return render_template("citizen/dashboard.html", data=citizen_data, page_title="Citizen Eco Portal")


# -----------------------------------------------------------------------------
# 4. AI WASTE SCANNER / CLASSIFICATION
# -----------------------------------------------------------------------------

@views_bp.route("/scanner", methods=["GET", "POST"])
@login_required
def waste_classifier():
    """AI Waste Scanner page with camera upload, instant classification, and tips."""
    result = None
    if request.method == "POST":
        file = request.files.get("image")
        notes = request.form.get("notes", "")
        capture_source = (request.form.get("capture_source") or "upload").strip().lower()
        try:
            capture_lat = float(request.form.get("capture_lat")) if request.form.get("capture_lat") else None
            capture_lng = float(request.form.get("capture_lng")) if request.form.get("capture_lng") else None
        except (TypeError, ValueError):
            capture_lat = capture_lng = None
        if file and file.filename != "":
            try:
                result = AIService.classify_image(
                    file,
                    user_id=current_user.id,
                    notes=notes,
                    capture_source=capture_source,
                    capture_lat=capture_lat,
                    capture_lng=capture_lng,
                )
                if result.get("needs_admin_review"):
                    flash(
                        f"Classified as {result['display_name']} ({result['confidence']}%) — flagged for Admin Review "
                        f"({result['authenticity']['authenticity_label']}: {result['authenticity']['reasons_text']}).",
                        "warning",
                    )
                else:
                    flash(f"Classified as {result['display_name']} ({result['confidence']}%)!", "success")
            except (ValueError, RuntimeError) as exc:
                flash(f"{exc}", "danger")
            except Exception as exc:
                flash(f"Classification error: {exc}", "danger")
        else:
            flash("Please choose an image file to classify.", "warning")

    # Recent scans (citizens see their personal scan logs, staff/admin see municipal history)
    if current_user.is_citizen:
        recent_scans = ClassificationLog.query.filter_by(user_id=current_user.id).order_by(
            ClassificationLog.created_at.desc()
        ).limit(8).all()
    else:
        recent_scans = ClassificationLog.query.order_by(
            ClassificationLog.created_at.desc()
        ).limit(8).all()

    return render_template(
        "scanner.html",
        result=result,
        recent_scans=recent_scans,
        page_title="AI Waste Scanner"
    )


@views_bp.route("/api/v1/classify", methods=["POST"])
@login_required
def api_classify():
    """AJAX endpoint for instant in-browser classification."""
    file = request.files.get("image")
    notes = request.form.get("notes", "")
    if not file:
        return jsonify({"error": "No image file provided"}), 400
    try:
        res = AIService.classify_image(file, user_id=current_user.id, notes=notes)
        return jsonify({"success": True, "data": res}), 200
    except (ValueError, RuntimeError) as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# -----------------------------------------------------------------------------
# 5. SMART BINS MANAGEMENT
# -----------------------------------------------------------------------------

@views_bp.route("/bins")
@login_required
def bins():
    """Smart Bins listing, zone filtering, status indicators, and modal creation."""
    zone_id = request.args.get("zone_id", type=int)
    waste_type = request.args.get("waste_type")
    status = request.args.get("status")
    search = request.args.get("search")

    bins_list = BinService.get_all_bins(
        zone_id=zone_id,
        waste_type=waste_type,
        status=status,
        search=search
    )
    zones = Zone.query.order_by(Zone.name).all()

    return render_template(
        "bins.html",
        bins=bins_list,
        zones=zones,
        selected_zone=zone_id,
        selected_waste_type=waste_type,
        selected_status=status,
        search_query=search or "",
        page_title="Smart Bins"
    )


@views_bp.route("/bins/new", methods=["POST"])
@admin_required
def create_bin():
    """Create a new smart receptacle with strict zone, GPS, and address validation."""
    try:
        data = {
            "bin_code": request.form.get("bin_code"),
            "zone_id": request.form.get("zone_id"),
            "name": request.form.get("name"),
            "waste_type": request.form.get("waste_type"),
            "capacity_liters": request.form.get("capacity_liters", 120),
            "current_fill_level": request.form.get("current_fill_level", 0),
            "battery_level": request.form.get("battery_level", 100),
            "latitude": request.form.get("latitude"),
            "longitude": request.form.get("longitude"),
            "address": request.form.get("address"),
            "status": "active",
        }
        new_bin = BinService.create_bin(data)
        AuditService.log(current_user, "register_smart_bin", "bin", new_bin.id, f"{new_bin.bin_code} in {new_bin.zone.name}")
        flash(f"Smart Receptacle '{new_bin.bin_code}' ({new_bin.name}) registered in {new_bin.zone.name}!", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error creating bin: {exc}", "danger")

    return redirect(url_for("views.bins"))


@views_bp.route("/zones/new", methods=["POST"])
@admin_required
def create_zone():
    """Administrator creates a new Municipal Zone stored in the database."""
    try:
        data = {
            "name": request.form.get("name"),
            "code": request.form.get("code"),
            "city": request.form.get("city"),
            "center_lat": request.form.get("center_lat"),
            "center_lng": request.form.get("center_lng"),
            "description": request.form.get("description"),
        }
        zone = BinService.create_zone(data)
        flash(f"Municipal Zone '{zone.name}' ({zone.code}) created and ready for smart bin assignment!", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error creating municipal zone: {exc}", "danger")

    return redirect(request.referrer or url_for("views.bins"))


@views_bp.route("/bins/<int:bin_id>/update-fill", methods=["POST"])
@staff_required
def update_bin_fill(bin_id):
    """Staff/Admin manually updates telemetry reading for a bin."""
    new_fill = request.form.get("fill_level", type=float)
    battery = request.form.get("battery_level", type=float)
    if new_fill is not None:
        try:
            BinService.update_fill_telemetry(bin_id, new_fill, battery)
            flash(f"Updated bin telemetry to {new_fill:.1f}% fill capacity.", "success")
        except Exception as exc:
            flash(f"Update failed: {exc}", "danger")
    return redirect(request.referrer or url_for("views.bins"))


@views_bp.route("/bins/<int:bin_id>/empty", methods=["POST"])
@staff_required
def empty_bin(bin_id):
    """Sanitation Staff marks bin as emptied, resets fill to 0%, and logs collection."""
    smart_bin = Bin.query.get_or_404(bin_id)
    fill_before = smart_bin.current_fill_level
    smart_bin.current_fill_level = 0.0
    smart_bin.status = "active"
    smart_bin.last_reading_at = datetime.utcnow()

    # Record completed collection log
    raw_weight = request.form.get("weight_kg", type=float)
    safe_weight = max(0.0, min(5000.0, raw_weight)) if raw_weight is not None else 32.5
    pickup = CollectionRecord(
        bin_id=smart_bin.id,
        staff_id=current_user.id if current_user.is_staff else None,
        scheduled_date=datetime.utcnow(),
        collected_at=datetime.utcnow(),
        status="completed",
        fill_level_before=fill_before,
        fill_level_after=0.0,
        waste_weight_kg=safe_weight,
        route_notes="Emptied by sanitation staff via smart receptacle console.",
    )
    db.session.add(pickup)

    # Auto-resolve any open alerts on this bin
    open_alerts = Alert.query.filter_by(bin_id=smart_bin.id, status="open").all()
    for al in open_alerts:
        al.resolve(current_user.id)

    db.session.commit()
    flash(f"Bin {smart_bin.bin_code} emptied! Reset to 0% fill level.", "success")
    return redirect(request.referrer or url_for("views.bins"))


@views_bp.route("/bins/<int:bin_id>/edit", methods=["POST"])
@admin_required
def edit_bin(bin_id):
    """Administrator updates smart bin parameters."""
    smart_bin = Bin.query.get_or_404(bin_id)
    smart_bin.name = request.form.get("name", smart_bin.name).strip()
    smart_bin.waste_type = request.form.get("waste_type", smart_bin.waste_type)
    smart_bin.capacity_liters = float(request.form.get("capacity_liters", smart_bin.capacity_liters))
    smart_bin.address = request.form.get("address", smart_bin.address).strip()
    zone_id = request.form.get("zone_id")
    if zone_id:
        smart_bin.zone_id = int(zone_id)
    db.session.commit()
    flash(f"Bin {smart_bin.bin_code} updated successfully.", "success")
    return redirect(request.referrer or url_for("views.bins"))


@views_bp.route("/bins/<int:bin_id>/delete", methods=["POST"])
@admin_required
def delete_bin(bin_id):
    """Administrator deletes a smart bin."""
    smart_bin = Bin.query.get_or_404(bin_id)
    code = smart_bin.bin_code
    db.session.delete(smart_bin)
    db.session.commit()
    flash(f"Smart Bin {code} has been permanently deleted from inventory.", "info")
    return redirect(url_for("views.bins"))



@views_bp.route("/bins/simulate-telemetry", methods=["POST"])
@admin_required
def simulate_telemetry():
    """Simulate live sensor telemetry wave across all active bins."""
    count = BinService.simulate_telemetry_wave()
    flash(f"Simulated live sensor wave across {count} bins. Fill levels and alerts updated!", "info")
    return redirect(request.referrer or url_for("views.bins"))


# -----------------------------------------------------------------------------
# 6. LIVE MONITORING
# -----------------------------------------------------------------------------

@views_bp.route("/monitoring")
@staff_required
def live_monitoring():
    """Live Monitoring telemetry center with real-time gauges and GIS map data."""
    all_bins = Bin.query.order_by(Bin.current_fill_level.desc()).all()
    zones = Zone.query.all()
    critical_bins = [b for b in all_bins if b.current_fill_level >= 85.0]
    near_full_bins = [b for b in all_bins if 70.0 <= b.current_fill_level < 85.0]
    
    return render_template(
        "monitoring.html",
        bins=all_bins,
        zones=zones,
        critical_bins=critical_bins,
        near_full_bins=near_full_bins,
        page_title="Live Monitoring"
    )


# -----------------------------------------------------------------------------
# 7. ALERTS
# -----------------------------------------------------------------------------

@views_bp.route("/alerts")
@staff_required
def alerts():
    """Urban Intelligence Command Center: Operational Alerts & Incident Telemetry."""
    # Seed baseline demo alerts only in debug mode if database alerts table is empty
    if current_app.debug and Alert.query.count() == 0:
        BinService.ensure_realistic_alerts_seeded()

    status_filter = request.args.get("status", "all")
    severity_filter = request.args.get("severity", "")
    type_filter = request.args.get("type", "")
    search_query = request.args.get("search", "").strip()
    sort_by = request.args.get("sort", "date_desc")

    # Global KPI Summary metrics (computed from entire database, independent of active filter)
    total_alerts_count = Alert.query.count()
    open_alerts_count = Alert.query.filter_by(status="open").count()
    ack_alerts_count = Alert.query.filter_by(status="acknowledged").count()
    critical_alerts_count = Alert.query.filter_by(severity="critical").count()
    resolved_alerts_count = Alert.query.filter_by(status="resolved").count()
    active_alerts_count = open_alerts_count + ack_alerts_count

    res_rate = round((resolved_alerts_count / total_alerts_count * 100), 1) if total_alerts_count > 0 else 100.0

    summary_stats = {
        "total": total_alerts_count,
        "open": open_alerts_count,
        "acknowledged": ack_alerts_count,
        "active": active_alerts_count,
        "critical": critical_alerts_count,
        "resolved": resolved_alerts_count,
        "resolution_rate": res_rate,
    }

    # Fleet Health Metrics
    total_bins = Bin.query.count()
    overflow_bins = Bin.query.filter(Bin.current_fill_level >= 85.0).count()
    near_full_bins = Bin.query.filter(Bin.current_fill_level >= 70.0, Bin.current_fill_level < 85.0).count()
    normal_bins = max(0, total_bins - overflow_bins - near_full_bins)
    avg_fill = round(db.session.query(db.func.avg(Bin.current_fill_level)).scalar() or 0.0, 1)
    avg_battery = round(db.session.query(db.func.avg(Bin.battery_level)).scalar() or 0.0, 1)

    online_bins = Bin.query.filter(Bin.status != "offline").count()
    online_rate = round((online_bins / total_bins * 100), 1) if total_bins > 0 else 100.0

    fleet_health = {
        "total_bins": total_bins,
        "normal_bins": normal_bins,
        "near_full_bins": near_full_bins,
        "overflow_bins": overflow_bins,
        "normal_pct": round((normal_bins / total_bins * 100), 1) if total_bins > 0 else 100.0,
        "near_full_pct": round((near_full_bins / total_bins * 100), 1) if total_bins > 0 else 0.0,
        "overflow_pct": round((overflow_bins / total_bins * 100), 1) if total_bins > 0 else 0.0,
        "avg_fill": avg_fill,
        "avg_battery": avg_battery,
        "online_rate": online_rate,
    }

    # Chart Data 1: Type Distribution
    type_counts = dict(db.session.query(Alert.alert_type, db.func.count(Alert.id)).group_by(Alert.alert_type).all())
    type_chart_labels = ["Bin Overflow", "Near Full", "Low Battery", "Sensor Fault", "Illegal Dumping", "Collection Delay"]
    type_chart_keys = ["overflow", "near_full", "battery_low", "sensor_fault", "illegal_dumping", "collection_delay"]
    type_chart_values = [type_counts.get(k, 0) for k in type_chart_keys]

    # Chart Data 2: Severity Distribution
    sev_counts = dict(db.session.query(Alert.severity, db.func.count(Alert.id)).group_by(Alert.severity).all())
    sev_chart_labels = ["Critical Priority", "High Priority", "Medium Priority"]
    sev_chart_values = [sev_counts.get("critical", 0), sev_counts.get("high", 0), sev_counts.get("medium", 0)]

    # Chart Data 3: Alerts Over Time (Past 7 days)
    now = datetime.utcnow()
    timeline_labels = []
    timeline_counts = []
    for i in range(6, -1, -1):
        day_date = (now - timedelta(days=i)).date()
        timeline_labels.append(day_date.strftime("%a (%b %d)"))
        d_start = datetime.combine(day_date, datetime.min.time())
        d_end = datetime.combine(day_date, datetime.max.time())
        c = Alert.query.filter(Alert.triggered_at >= d_start, Alert.triggered_at <= d_end).count()
        timeline_counts.append(c)

    chart_payload = {
        "type_labels": type_chart_labels,
        "type_values": type_chart_values,
        "sev_labels": sev_chart_labels,
        "sev_values": sev_chart_values,
        "timeline_labels": timeline_labels,
        "timeline_values": timeline_counts,
    }

    # Live Activity Feed (latest 7 events)
    recent_alerts = Alert.query.order_by(Alert.triggered_at.desc()).limit(7).all()

    # Query with joins for searching across related entities
    query = Alert.query.join(Bin, Alert.bin_id == Bin.id, isouter=True).join(Zone, Alert.zone_id == Zone.id, isouter=True)

    if status_filter != "all":
        query = query.filter(Alert.status == status_filter)
    if severity_filter:
        query = query.filter(Alert.severity == severity_filter)
    if type_filter:
        query = query.filter(Alert.alert_type == type_filter)
    if search_query:
        sq = f"%{search_query}%"
        query = query.filter(
            or_(
                Bin.bin_code.ilike(sq),
                Bin.name.ilike(sq),
                Bin.address.ilike(sq),
                Zone.name.ilike(sq),
                Alert.message.ilike(sq),
                Alert.alert_type.ilike(sq),
            )
        )

    # Sorting
    if sort_by == "date_asc":
        query = query.order_by(Alert.triggered_at.asc())
    elif sort_by == "priority_desc":
        priority_weight = case(
            (Alert.severity == "critical", 1),
            (Alert.severity == "high", 2),
            (Alert.severity == "medium", 3),
            else_=4
        )
        query = query.order_by(priority_weight, Alert.triggered_at.desc())
    elif sort_by == "fill_desc":
        query = query.order_by(Bin.current_fill_level.desc(), Alert.triggered_at.desc())
    else:  # date_desc
        query = query.order_by(Alert.triggered_at.desc())

    alerts_list = query.all()

    alert_types_list = [
        {"code": "overflow", "label": "Bin Overflow"},
        {"code": "near_full", "label": "Near Full Warning"},
        {"code": "battery_low", "label": "Low Battery"},
        {"code": "sensor_fault", "label": "Sensor Malfunction"},
        {"code": "illegal_dumping", "label": "Illegal Dumping"},
        {"code": "collection_delay", "label": "Collection Delay"},
    ]

    return render_template(
        "alerts.html",
        alerts=alerts_list,
        summary_stats=summary_stats,
        fleet_health=fleet_health,
        chart_payload=chart_payload,
        recent_feed=recent_alerts,
        selected_status=status_filter,
        selected_severity=severity_filter,
        selected_type=type_filter,
        search_query=search_query,
        selected_sort=sort_by,
        alert_types=alert_types_list,
        page_title="Urban Intelligence • Operational Alerts"
    )


@views_bp.route("/alerts/<int:alert_id>/json")
@login_required
def alert_detail_json(alert_id):
    """Return JSON details of an individual alert for modal viewing."""
    alert = Alert.query.get_or_404(alert_id)
    return jsonify(alert.to_dict())


@views_bp.route("/alerts/<int:alert_id>/acknowledge", methods=["POST"])
@staff_required
def acknowledge_alert(alert_id):
    """Mark alert as acknowledged."""
    alert = Alert.query.get_or_404(alert_id)
    alert.acknowledge()
    db.session.commit()
    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({"success": True, "message": f"Alert #{alert.id} acknowledged.", "status": alert.status})
    flash(f"Alert #{alert.id} acknowledged.", "info")
    return redirect(request.referrer or url_for("views.alerts"))


@views_bp.route("/alerts/<int:alert_id>/resolve", methods=["POST"])
@staff_required
def resolve_alert(alert_id):
    """Mark alert as resolved."""
    alert = Alert.query.get_or_404(alert_id)
    alert.resolve(current_user.id)
    db.session.commit()
    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({
            "success": True,
            "message": f"Alert #{alert.id} resolved by {current_user.full_name}!",
            "status": alert.status,
            "resolved_by": current_user.full_name,
            "resolved_at": alert.resolved_at.strftime("%Y-%m-%d %H:%M") if alert.resolved_at else None
        })
    flash(f"Alert #{alert.id} resolved by {current_user.full_name}!", "success")
    return redirect(request.referrer or url_for("views.alerts"))


# -----------------------------------------------------------------------------
# 8. COLLECTIONS MANAGEMENT
# -----------------------------------------------------------------------------

@views_bp.route("/alerts/<int:alert_id>/dispatch", methods=["POST"])
@admin_required
def dispatch_alert(alert_id):
    """Convert an active Alert into a scheduled CollectionRecord dispatch with one click."""
    alert = Alert.query.get_or_404(alert_id)
    if not alert.bin_id:
        flash("Cannot create dispatch: alert is not linked to a smart bin.", "warning")
        return redirect(url_for("views.alerts"))

    staff_id = request.form.get("staff_id", type=int)
    if not staff_id and alert.bin and alert.bin.zone_id:
        zone_staff = User.query.filter_by(role="staff", is_active=True, zone_id=alert.bin.zone_id).first()
        if zone_staff:
            staff_id = zone_staff.id

    record = CollectionRecord(
        bin_id=alert.bin_id,
        staff_id=staff_id,
        scheduled_date=datetime.utcnow(),
        status="scheduled",
        fill_level_before=alert.bin.current_fill_level if alert.bin else None,
        route_notes=f"Dispatched from Alert #ALT-{alert.id:04d}: {alert.message}",
    )
    if alert.status == "open":
        alert.acknowledge()
    db.session.add(record)
    db.session.commit()
    flash(f"Scheduled dispatch for {alert.bin.bin_code} from Alert #ALT-{alert.id:04d}!", "success")
    return redirect(request.referrer or url_for("views.collections"))


@views_bp.route("/collections")
@views_bp.route("/staff/dispatches")
@staff_required
def collections():
    """Sanitation collection runs, scheduling, and historical records."""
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

    # If sanitation staff, show their assigned tasks OR unassigned dispatches in their zone (case/whitespace normalized)
    if current_user.is_staff:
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

    staff_members = User.query.filter_by(role="staff", is_active=True).order_by(User.full_name).all()
    bins_available = Bin.query.order_by(Bin.bin_code).all()

    return render_template(
        "collections.html",
        collections=records,
        staff_members=staff_members,
        bins=bins_available,
        selected_status=status_filter,
        page_title="Collections"
    )


@views_bp.route("/collections/<int:record_id>/assign", methods=["POST"])
@admin_required
def assign_collection_staff(record_id):
    """Admin assigns or reassigns a CollectionRecord dispatch to a registered staff user."""
    record = CollectionRecord.query.get_or_404(record_id)
    staff_id = request.form.get("staff_id", type=int)
    if staff_id:
        staff = User.query.filter_by(id=staff_id, role="staff", is_active=True).first()
        if not staff:
            flash("Selected user is not an active Staff member.", "danger")
            return redirect(url_for("views.collections"))
        record.staff_id = staff.id
        flash(f"Dispatch #{record.id} assigned to {staff.full_name}.", "success")
    else:
        record.staff_id = None
        flash(f"Dispatch #{record.id} set to Unassigned.", "info")
    db.session.commit()
    return redirect(request.referrer or url_for("views.collections"))


@views_bp.route("/collections/new", methods=["POST"])
@staff_required
def create_collection():
    """Schedule a new waste collection pickup."""
    try:
        bin_id = int(request.form.get("bin_id"))
        staff_id = request.form.get("staff_id")
        scheduled_date_str = request.form.get("scheduled_date")
        notes = request.form.get("route_notes", "")

        sched_dt = datetime.strptime(scheduled_date_str, "%Y-%m-%dT%H:%M") if scheduled_date_str else datetime.utcnow()

        if not staff_id and current_user.is_staff:
            staff_id = current_user.id

        record = CollectionRecord(
            bin_id=bin_id,
            staff_id=int(staff_id) if staff_id else None,
            scheduled_date=sched_dt,
            status="scheduled",
            route_notes=notes,
        )
        db.session.add(record)
        db.session.commit()
        flash("Collection task scheduled successfully!", "success")
    except Exception as exc:
        flash(f"Error scheduling collection: {exc}", "danger")

    return redirect(url_for("views.collections"))


@views_bp.route("/collections/<int:record_id>/start", methods=["POST"])
@staff_required
def start_collection(record_id):
    """Mark collection run as in-progress."""
    record = CollectionRecord.query.get_or_404(record_id)
    record.status = "in_progress"
    if not record.staff_id:
        record.staff_id = current_user.id
    db.session.commit()
    flash(f"Collection for {record.bin.bin_code} marked as In Progress.", "info")
    return redirect(url_for("views.collections"))


@views_bp.route("/collections/<int:record_id>/complete", methods=["POST"])
@staff_required
def complete_collection(record_id):
    """Mark collection complete, record waste weight, and reset bin fill level."""
    record = CollectionRecord.query.get_or_404(record_id)
    weight = request.form.get("waste_weight_kg", type=float) or 35.0
    notes = request.form.get("route_notes", "")
    record.complete_collection(weight_kg=weight, notes=notes)
    
    # Auto-resolve related open overflow alerts on this bin
    open_alerts = Alert.query.filter_by(bin_id=record.bin_id, status="open").all()
    for al in open_alerts:
        al.resolve(current_user.id)

    db.session.commit()
    flash(f"Collection completed! Logged {weight:.1f} kg. Bin {record.bin.bin_code} reset to 0% fill level.", "success")
    return redirect(url_for("views.collections"))


# -----------------------------------------------------------------------------
# 9. ANALYTICS
# -----------------------------------------------------------------------------

@views_bp.route("/analytics")
@admin_required
def analytics():
    """Detailed municipal solid waste analytics, volume totals, and efficiency trends."""
    total_bins = Bin.query.count()
    total_collected_weight = (
        db.session.query(db.func.sum(CollectionRecord.waste_weight_kg))
        .filter(CollectionRecord.status == "completed")
        .scalar() or 0.0
    )
    total_completed_collections = CollectionRecord.query.filter_by(status="completed").count()
    total_classifications = ClassificationLog.query.count()
    resolved_alerts_count = Alert.query.filter_by(status="resolved").count()

    zones = Zone.query.all()
    zone_stats = []
    for z in zones:
        b_count = len(z.bins)
        avg_fill = (sum(b.current_fill_level for b in z.bins) / b_count) if b_count > 0 else 0.0
        zone_stats.append({
            "name": z.name,
            "code": z.code,
            "bin_count": b_count,
            "avg_fill": round(avg_fill, 1),
            "alerts": len(z.alerts),
        })

    # Real 4-week collection payload trend from CollectionRecord
    now = datetime.utcnow()
    weekly_yield_labels = []
    weekly_yield_data = []
    for w in range(3, -1, -1):
        end_dt = now - timedelta(days=w * 7)
        start_dt = end_dt - timedelta(days=7)
        label = "Current Week" if w == 0 else f"Week -{w}"
        weekly_yield_labels.append(label)
        week_weight = (
            db.session.query(db.func.sum(CollectionRecord.waste_weight_kg))
            .filter(
                CollectionRecord.status == "completed",
                CollectionRecord.collected_at >= start_dt,
                CollectionRecord.collected_at < end_dt,
            )
            .scalar() or 0.0
        )
        weekly_yield_data.append(round(float(week_weight), 1))

    return render_template(
        "analytics.html",
        total_bins=total_bins,
        total_weight=round(total_collected_weight, 1),
        completed_collections=total_completed_collections,
        total_classifications=total_classifications,
        resolved_alerts=resolved_alerts_count,
        zone_stats=zone_stats,
        weekly_yield_labels=weekly_yield_labels,
        weekly_yield_data=weekly_yield_data,
        page_title="Analytics"
    )


@views_bp.route("/analytics/export-csv")
@admin_required
def export_csv():
    """Download bin performance and telemetry metrics as CSV."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Bin Code", "Name", "Zone", "Waste Type", "Current Fill %", "Battery %", "Status", "Address"
    ])

    bins = Bin.query.all()
    for b in bins:
        writer.writerow([
            b.bin_code,
            b.name,
            b.zone.name if b.zone else "",
            b.waste_type,
            b.current_fill_level,
            b.battery_level,
            b.status,
            b.address or "",
        ])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment;filename=ecosmart_bins_report.csv"}
    )


# -----------------------------------------------------------------------------
# 10. CITIZEN & FIELD REPORTS
# -----------------------------------------------------------------------------

@views_bp.route("/reports")
@login_required
def reports():
    """Incident reports list: Citizens see their own complaints; Staff/Admin see all municipal complaints."""
    status_filter = request.args.get("status", "all")
    query = Report.query
    if current_user.is_citizen:
        query = query.filter_by(user_id=current_user.id)
    if status_filter != "all":
        query = query.filter_by(status=status_filter)

    reports_list = query.order_by(Report.created_at.desc()).all()
    bins_list = Bin.query.order_by(Bin.bin_code).all()
    zones_list = Zone.query.order_by(Zone.name).all()

    return render_template(
        "reports.html",
        reports=reports_list,
        bins=bins_list,
        zones=zones_list,
        selected_status=status_filter,
        page_title="Reports"
    )


@views_bp.route("/reports/new", methods=["POST"])
@login_required
def create_report():
    """Submit a new citizen/field issue report."""
    try:
        report_type = request.form.get("report_type", "general")
        description = request.form.get("description", "").strip()
        bin_id = request.form.get("bin_id")
        zone_id = request.form.get("zone_id")
        lat = request.form.get("latitude", type=float)
        lng = request.form.get("longitude", type=float)

        if not description:
            flash("Please provide an incident description.", "warning")
            return redirect(url_for("views.reports"))

        # Optional photo upload with strict extension and Pillow integrity validation
        saved_filename = None
        file = request.files.get("photo")
        if file and file.filename != "":
            fname = secure_filename(file.filename)
            ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
            allowed_exts = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
            if ext not in allowed_exts:
                flash(f"Invalid image format (.{ext}). Supported formats: {', '.join(sorted(allowed_exts)).upper()}.", "warning")
                return redirect(url_for("views.reports"))

            upload_dir = current_app.config["REPORT_UPLOADS"]
            upload_dir.mkdir(parents=True, exist_ok=True)
            saved_filename = f"rep_{int(datetime.utcnow().timestamp())}_{fname}"
            save_target = upload_dir / saved_filename
            file.save(str(save_target))
            try:
                Image.MAX_IMAGE_PIXELS = 25_000_000
                with Image.open(str(save_target)) as img_check:
                    img_check.verify()
            except Exception:
                if save_target.exists():
                    save_target.unlink()
                flash("Uploaded attachment is not a valid image file.", "danger")
                return redirect(url_for("views.reports"))

        new_rep = Report(
            user_id=current_user.id,
            bin_id=int(bin_id) if bin_id else None,
            zone_id=int(zone_id) if zone_id else None,
            report_type=report_type,
            description=description,
            image_filename=saved_filename,
            latitude=lat,
            longitude=lng,
            status="pending",
        )
        db.session.add(new_rep)
        db.session.commit()
        flash("Incident report submitted successfully! Our dispatch team has been notified.", "success")
    except Exception as exc:
        flash(f"Error submitting report: {exc}", "danger")

    return redirect(url_for("views.reports"))


@views_bp.route("/reports/<int:report_id>/update-status", methods=["POST"])
@admin_required
def update_report_status(report_id):
    """Admin updates report investigation status."""
    report = Report.query.get_or_404(report_id)
    new_status = request.form.get("status")
    notes = request.form.get("admin_notes", "")
    if new_status in ["pending", "investigating", "resolved", "dismissed"]:
        report.status = new_status
        if notes:
            report.admin_notes = notes
        if report.user_id:
            NotificationService.notify_user(
                report.user_id,
                f"Complaint #{report.id} Updated",
                f"Your {report.report_type.replace('_', ' ')} complaint status is now {new_status.capitalize()}.",
                category="complaint",
                link="/reports",
            )
        db.session.commit()
        AuditService.log(current_user, "update_complaint_status", "report", report.id, f"Status -> {new_status}")
        flash(f"Report #{report.id} marked as {new_status.capitalize()}.", "success")
    return redirect(request.referrer or url_for("views.reports"))


# -----------------------------------------------------------------------------
# 11. USER MANAGEMENT
# -----------------------------------------------------------------------------

@views_bp.route("/users")
@admin_required
def user_management():
    """Directory of system users, role filters, and add user modal."""
    role_filter = request.args.get("role", "all")
    query = User.query
    if role_filter != "all":
        query = query.filter_by(role=role_filter)
    users_list = query.order_by(User.created_at.desc()).all()
    zones = Zone.query.order_by(Zone.name).all()

    return render_template(
        "users.html",
        users=users_list,
        zones=zones,
        selected_role=role_filter,
        page_title="User Management"
    )


@views_bp.route("/users/new", methods=["POST"])
@admin_required
def create_user():
    """Admin registers a new user or staff member with validation."""
    try:
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        full_name = request.form.get("full_name", "").strip()
        role = request.form.get("role", "citizen").strip().lower()
        phone = request.form.get("phone", "").strip()
        zone_id = request.form.get("zone_id")
        password = request.form.get("password", "EcoSmart@2026")

        if role not in ["admin", "staff", "citizen"]:
            role = "citizen"

        # Validate username
        valid_u, err_u = User.validate_username(username)
        if not valid_u:
            flash(err_u, "danger")
            return redirect(url_for("views.user_management"))

        if User.query.filter_by(username=username).first():
            flash(f"Username '{username}' already exists. Please choose a different handle.", "danger")
            return redirect(url_for("views.user_management"))

        # Validate email
        valid_e, err_e = User.validate_email(email)
        if not valid_e:
            flash(err_e, "danger")
            return redirect(url_for("views.user_management"))

        if User.query.filter_by(email=email).first():
            flash(f"Email '{email}' is already registered to another account.", "danger")
            return redirect(url_for("views.user_management"))

        # Validate phone
        valid_ph, err_ph = User.validate_phone(phone)
        if not valid_ph:
            flash(err_ph, "danger")
            return redirect(url_for("views.user_management"))

        # Validate password
        valid_p, err_p = User.validate_password(password)
        if not valid_p:
            flash(err_p, "danger")
            return redirect(url_for("views.user_management"))

        new_u = User(
            username=username,
            email=email,
            full_name=full_name or username,
            role=role,
            phone=phone or None,
            zone_id=int(zone_id) if zone_id else None,
            is_active=True,
        )
        new_u.set_password(password)
        db.session.add(new_u)
        db.session.commit()
        AuditService.log(current_user, f"create_{new_u.role}_user", "user", new_u.id, f"Created @{new_u.username} ({new_u.role})")
        flash(f"User account created for {new_u.full_name} ({new_u.role.capitalize()})!", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error creating user: {exc}", "danger")

    return redirect(url_for("views.user_management"))


@views_bp.route("/users/<int:user_id>/toggle-status", methods=["POST"])
@admin_required
def toggle_user_status(user_id):
    """Toggle user active / inactive status."""
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot deactivate your own administrative account.", "warning")
        return redirect(url_for("views.user_management"))

    user.is_active = not user.is_active
    db.session.commit()
    state = "activated" if user.is_active else "deactivated"
    flash(f"Account for {user.username} has been {state}.", "info")
    return redirect(url_for("views.user_management"))


@views_bp.route("/users/<int:user_id>/update-role", methods=["POST"])
@admin_required
def update_user_role(user_id):
    """Administrator updates a user's authorized role and optional operational zone."""
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot modify your own administrative role.", "warning")
        return redirect(url_for("views.user_management"))

    new_role = (request.form.get("role") or "").strip().lower()
    if new_role not in ("admin", "staff", "citizen"):
        flash("Invalid role specified.", "danger")
        return redirect(url_for("views.user_management"))

    zone_id = request.form.get("zone_id")
    old_role = user.role
    user.role = new_role
    if zone_id is not None and zone_id != "":
        user.zone_id = int(zone_id)
    db.session.commit()
    AuditService.log(current_user, "update_user_role", "user", user.id, f"@{user.username}: {old_role} -> {new_role}")
    flash(f"Updated @{user.username} role to {new_role.capitalize()}.", "success")
    return redirect(url_for("views.user_management"))


@views_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    """Administrator deletes user account."""
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot delete your own administrative account.", "warning")
        return redirect(url_for("views.user_management"))

    username = user.username
    db.session.delete(user)
    db.session.commit()
    flash(f"User account for '{username}' has been deleted.", "info")
    return redirect(url_for("views.user_management"))



# -----------------------------------------------------------------------------
# 12. PROFILE & SETTINGS
# -----------------------------------------------------------------------------

@views_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """Profile settings, username & personal information update, password change, and system thresholds."""
    if request.method == "POST":
        action = request.form.get("action")
        if action == "profile":
            new_username = request.form.get("username", "").strip()
            new_full_name = request.form.get("full_name", "").strip()
            new_email = request.form.get("email", "").strip().lower()
            new_phone = request.form.get("phone", "").strip()
            new_address = request.form.get("address", "").strip()

            # 1. Validate Username
            if not new_username:
                flash("Username cannot be empty. Please provide a valid username.", "danger")
                return redirect(url_for("views.settings"))

            valid_u, err_u = User.validate_username(new_username)
            if not valid_u:
                flash(err_u, "danger")
                return redirect(url_for("views.settings"))

            # Check uniqueness of username against other accounts
            if new_username != current_user.username:
                existing_user = User.query.filter(User.username == new_username, User.id != current_user.id).first()
                if existing_user:
                    flash(f"The username '{new_username}' is already taken by another account. Please choose a different username.", "danger")
                    return redirect(url_for("views.settings"))

            # 2. Validate Full Name
            if not new_full_name:
                flash("Full Name cannot be empty.", "danger")
                return redirect(url_for("views.settings"))
            if len(new_full_name) > 120:
                flash("Full Name cannot exceed 120 characters.", "danger")
                return redirect(url_for("views.settings"))

            # 3. Validate Email
            if not new_email:
                flash("Email address cannot be empty.", "danger")
                return redirect(url_for("views.settings"))

            valid_e, err_e = User.validate_email(new_email)
            if not valid_e:
                flash(err_e, "danger")
                return redirect(url_for("views.settings"))

            # Check uniqueness of email against other accounts
            if new_email != current_user.email:
                existing_email = User.query.filter(User.email == new_email, User.id != current_user.id).first()
                if existing_email:
                    flash(f"The email address '{new_email}' is already registered to another account.", "danger")
                    return redirect(url_for("views.settings"))

            # 4. Validate Contact Number (Optional)
            valid_ph, err_ph = User.validate_phone(new_phone)
            if not valid_ph:
                flash(err_ph, "danger")
                return redirect(url_for("views.settings"))

            # 5. Persist updates securely to SQLite (role is protected and cannot be self-modified)
            try:
                prev_username = current_user.username
                current_user.username = new_username
                current_user.full_name = new_full_name
                current_user.email = new_email
                current_user.phone = new_phone or None
                current_user.address = new_address[:255] if new_address else None
                current_user.updated_at = datetime.utcnow()
                db.session.commit()

                if prev_username != new_username:
                    flash(f"Profile updated successfully! Your username was changed from '{prev_username}' to '{new_username}'.", "success")
                else:
                    flash("Profile details updated successfully!", "success")
            except Exception as exc:
                db.session.rollback()
                current_app.logger.error(f"Error updating user profile: {exc}")
                flash("A database error occurred while updating profile details. Please try again.", "danger")

            return redirect(url_for("views.settings"))
        elif action == "password":
            cur_pass = request.form.get("current_password", "")
            new_pass = request.form.get("new_password", "")
            conf_pass = request.form.get("confirm_password", "")

            if not current_user.check_password(cur_pass):
                flash("Current password is incorrect.", "danger")
            elif new_pass != conf_pass:
                flash("New passwords do not match.", "warning")
            else:
                valid_p, err_p = User.validate_password(new_pass)
                if not valid_p:
                    flash(err_p, "warning")
                else:
                    current_user.set_password(new_pass)
                    db.session.commit()
                    flash("Password changed successfully!", "success")

    db_uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    db_engine = "PostgreSQL (Production)" if "postgres" in db_uri else "SQLite (ACID Compliant)"
    ai_info = AIService.get_runtime_info()

    return render_template(
        "settings.html",
        page_title="Settings",
        db_engine=db_engine,
        ai_info=ai_info,
        near_full_threshold=int(current_app.config.get("ALERT_NEAR_FULL_THRESHOLD", 70)),
        overflow_threshold=int(current_app.config.get("ALERT_OVERFLOW_THRESHOLD", 85)),
        battery_threshold=int(current_app.config.get("ALERT_BATTERY_LOW_THRESHOLD", 20)),
        confidence_threshold=round(float(current_app.config.get("AI_CONFIDENCE_THRESHOLD", 0.60)) * 100, 1),
    )


# -----------------------------------------------------------------------------
# 13. FILE SERVING FOR UPLOADS (PERSISTENT VOLUMES / LOCAL STORAGE)
# -----------------------------------------------------------------------------

@views_bp.route("/uploads/<category>/<filename>")
def uploaded_file(category, filename):
    """Serve uploaded user content from persistent volume or default uploads directory."""
    try:
        clean_category = secure_filename(category)
        clean_filename = secure_filename(filename)
        base_upload = Path(current_app.config.get("UPLOAD_FOLDER"))
        target_dir = base_upload / clean_category
        if not target_dir.exists():
            target_dir = Path(__file__).resolve().parent.parent / "static" / "uploads" / clean_category
        return send_from_directory(str(target_dir), clean_filename)
    except Exception as exc:
        current_app.logger.error(f"Error serving upload {category}/{filename}: {exc}")
        return "File not found", 404


# -----------------------------------------------------------------------------
# 14. ROLE-SPECIFIC PICKUP WORKFLOWS, NOTIFICATIONS & AUDIT LOGS
# -----------------------------------------------------------------------------

@views_bp.route("/citizen/pickups/new", methods=["POST"])
@citizen_required
def citizen_create_pickup():
    """Citizen schedules a new door-to-door or zone waste collection request."""
    try:
        req = PickupService.create_citizen_pickup(current_user, request.form)
        flash(f"Pickup request {req.request_code} scheduled successfully!", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Could not schedule pickup: {exc}", "danger")
    return redirect(url_for("views.citizen_dashboard"))


@views_bp.route("/citizen/pickups/<int:pickup_id>/cancel", methods=["POST"])
@citizen_required
def citizen_cancel_pickup(pickup_id):
    """Citizen cancels an eligible personal pickup request."""
    try:
        req = PickupService.cancel_by_citizen(current_user, pickup_id)
        flash(f"Pickup request {req.request_code} has been cancelled.", "info")
    except PermissionError as exc:
        flash(str(exc), "danger")
    except Exception as exc:
        db.session.rollback()
        flash(f"Could not cancel pickup: {exc}", "danger")
    return redirect(url_for("views.citizen_dashboard"))


@views_bp.route("/staff/pickups/<int:pickup_id>/accept", methods=["POST"])
@staff_only_required
def staff_accept_pickup(pickup_id):
    """Sanitation Staff accepts an assigned pickup task."""
    try:
        req = PickupService.update_staff_status(current_user, pickup_id, "accepted")
        flash(f"Accepted task {req.request_code}. Ready for dispatch!", "success")
    except PermissionError as exc:
        flash(str(exc), "danger")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error updating task: {exc}", "danger")
    return redirect(url_for("views.staff_dashboard"))


@views_bp.route("/staff/pickups/<int:pickup_id>/start", methods=["POST"])
@staff_only_required
def staff_start_pickup(pickup_id):
    """Sanitation Staff marks an assigned/accepted pickup as in progress."""
    try:
        req = PickupService.update_staff_status(current_user, pickup_id, "in_progress")
        flash(f"Pickup {req.request_code} is now In Progress.", "info")
    except PermissionError as exc:
        flash(str(exc), "danger")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error updating task: {exc}", "danger")
    return redirect(url_for("views.staff_dashboard"))


@views_bp.route("/staff/pickups/<int:pickup_id>/complete", methods=["POST"])
@staff_only_required
def staff_complete_pickup(pickup_id):
    """Sanitation Staff completes an assigned pickup gated by GPS geofence, live camera photo, AI check, and Citizen PIN."""
    try:
        req = db.session.get(PickupRequest, pickup_id)
        if not req:
            raise ValueError("Pickup request not found.")
        if req.staff_id != current_user.id:
            raise PermissionError("You are only authorized to update tasks assigned to you.")
        if req.status in ("completed", "cancelled"):
            raise ValueError(f"Pickup {req.request_code} is already {req.status}.")

        # 1. Require Live GPS Coordinates
        raw_lat = request.form.get("proof_lat")
        raw_lng = request.form.get("proof_lng")
        try:
            proof_lat = float(raw_lat) if raw_lat not in (None, "") else current_user.last_lat
            proof_lng = float(raw_lng) if raw_lng not in (None, "") else current_user.last_lng
        except (TypeError, ValueError):
            proof_lat = proof_lng = None

        if proof_lat is None or proof_lng is None or not (-90.0 <= proof_lat <= 90.0 and -180.0 <= proof_lng <= 180.0):
            flash("Live GPS coordinates are required to complete a pickup. Please enable GPS and try again.", "danger")
            return redirect(url_for("views.staff_dashboard"))

        # 2. Require Proof Photo
        photo_file = request.files.get("completion_photo")
        if not photo_file or not photo_file.filename:
            flash("A live camera proof photograph is required to complete this pickup.", "danger")
            return redirect(url_for("views.staff_dashboard"))

        capture_source = (request.form.get("capture_source") or "upload").strip().lower()
        review_reasons = []

        # 3. GPS Geofence Check (<= 100 meters)
        target_lat = req.latitude if req.latitude is not None else (req.zone.center_lat if req.zone else None)
        target_lng = req.longitude if req.longitude is not None else (req.zone.center_lng if req.zone else None)
        distance_m = None
        if target_lat is not None and target_lng is not None:
            from app.services.ml_analytics_service import haversine_km
            distance_m = round(haversine_km(proof_lat, proof_lng, target_lat, target_lng) * 1000.0, 1)
            if distance_m > 100.0:
                review_reasons.append(f"GPS geofence exceeded ({distance_m:.1f}m > 100m allowed)")

        # 4. Citizen 4-digit Completion PIN Check
        submitted_pin = (request.form.get("completion_pin") or "").strip()
        if req.completion_pin:
            if submitted_pin and submitted_pin == req.completion_pin:
                req.pin_verified = True
            else:
                req.pin_verified = False
                review_reasons.append("Citizen 4-digit completion PIN missing or mismatched")

        # 5. Save photo, weight, and run Authenticity + MobileNetV2 ONNX checks
        req = PickupService.update_staff_status(
            current_user,
            pickup_id,
            "completed",
            actual_weight=request.form.get("actual_weight_kg"),
            notes=request.form.get("completion_notes"),
            photo_file=photo_file,
        )
        req.proof_lat = proof_lat
        req.proof_lng = proof_lng
        req.distance_from_target_m = distance_m
        current_user.last_lat = proof_lat
        current_user.last_lng = proof_lng
        current_user.last_gps_at = datetime.utcnow()

        if capture_source != "camera":
            review_reasons.append("Proof photo was not captured via live device camera")

        col_folder = current_app.config.get("COLLECTION_UPLOADS")
        if col_folder and req.completion_photo:
            proof_path = Path(col_folder) / req.completion_photo
            if proof_path.exists():
                auth_res = verify_image_authenticity(
                    proof_path,
                    capture_source=capture_source,
                    capture_lat=proof_lat,
                    capture_lng=proof_lng,
                )
                req.proof_sha256 = auth_res["sha256"]
                req.proof_phash = auth_res["phash"]
                req.proof_authenticity_score = auth_res["authenticity_score"]
                req.proof_authenticity_label = auth_res["authenticity_label"]
                if auth_res["needs_admin_review"]:
                    review_reasons.append(f"{auth_res['authenticity_label']}: {auth_res['reasons_text']}")
                try:
                    ai_proof = AIService.classify_saved_image(proof_path)
                    req.proof_predicted_category = ai_proof["category"]
                    req_cat = (req.waste_category or "").strip().lower()
                    ai_stream = (ai_proof.get("stream") or "").strip().lower()
                    if req_cat and ai_proof["category"] != req_cat and req_cat not in ai_stream:
                        review_reasons.append(
                            f"Waste class mismatch (expected {req_cat}, AI detected {ai_proof['category']} {ai_proof['confidence']}%)"
                        )
                except Exception:
                    pass

        # 6. Rapid consecutive completion check (< 120 seconds since last completed pickup by same staff)
        recent_other = (
            PickupRequest.query.filter(
                PickupRequest.staff_id == current_user.id,
                PickupRequest.id != req.id,
                PickupRequest.status.in_(["completed", "PENDING_REVIEW"]),
                PickupRequest.completed_at >= datetime.utcnow() - timedelta(seconds=120),
            )
            .first()
        )
        if recent_other:
            review_reasons.append(f"Rapid consecutive completion (<2 min after {recent_other.request_code})")

        if review_reasons:
            req.status = "PENDING_REVIEW"
            req.needs_admin_review = True
            req.proof_authenticity_reasons = "; ".join(review_reasons)
            NotificationService.notify_admins(
                "Pickup Flagged for Proof-of-Work Review",
                f"{req.request_code} by {current_user.full_name} requires review: {req.proof_authenticity_reasons}",
                category="alert",
                link="/admin/dashboard",
            )
            db.session.commit()
            flash(f"Pickup {req.request_code} routed to PENDING_REVIEW: {req.proof_authenticity_reasons}", "warning")
        else:
            req.needs_admin_review = False
            req.proof_authenticity_reasons = "All Proof-of-Work checks passed"
            db.session.commit()
            flash(f"Pickup {req.request_code} verified and completed ({req.actual_weight_kg:.1f} kg)!", "success")
    except PermissionError as exc:
        flash(str(exc), "danger")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error completing pickup: {exc}", "danger")
    return redirect(url_for("views.staff_dashboard"))


@views_bp.route("/admin/pickups/<int:pickup_id>/review", methods=["POST"])
@admin_required
def admin_review_pickup(pickup_id):
    """Admin approves or rejects a PENDING_REVIEW pickup."""
    req = PickupRequest.query.get_or_404(pickup_id)
    decision = (request.form.get("decision") or "").strip().lower()
    if decision == "approve":
        req.status = "completed"
        req.needs_admin_review = False
        db.session.commit()
        AuditService.log(current_user, "admin_approve_pickup", "pickup_request", req.id, f"Approved {req.request_code}")
        flash(f"Pickup {req.request_code} approved as COMPLETED.", "success")
    elif decision == "reject":
        req.status = "assigned"
        req.needs_admin_review = False
        req.completed_at = None
        db.session.commit()
        AuditService.log(current_user, "admin_reject_pickup", "pickup_request", req.id, f"Rejected proof for {req.request_code}")
        flash(f"Pickup {req.request_code} returned to Staff for re-collection.", "warning")
    return redirect(url_for("views.admin_dashboard"))


@views_bp.route("/staff/pickups/<int:pickup_id>/miss", methods=["POST"])
@staff_only_required
def staff_miss_pickup(pickup_id):
    """Sanitation Staff escalates a pickup as Blocked / Inaccessible / Invalid Report to Admin."""
    try:
        issue_type = (request.form.get("issue_type") or "Blocked / Inaccessible").strip()
        reason = (request.form.get("missed_reason") or "").strip()
        full_reason = f"[{issue_type}] {reason}" if reason else issue_type
        req = PickupService.update_staff_status(
            current_user,
            pickup_id,
            "missed",
            notes=full_reason,
        )
        req.needs_admin_review = True
        req.proof_authenticity_reasons = f"Escalated by Staff: {full_reason}"
        db.session.commit()
        flash(f"Pickup {req.request_code} escalated to Admin ({issue_type}).", "warning")
    except PermissionError as exc:
        flash(str(exc), "danger")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error escalating pickup: {exc}", "danger")
    return redirect(url_for("views.staff_dashboard"))


@views_bp.route("/admin/pickups/<int:pickup_id>/assign", methods=["POST"])
@admin_required
def admin_assign_pickup(pickup_id):
    """Admin assigns a citizen pickup request to an active staff member."""
    staff_id = request.form.get("staff_id", type=int)
    if not staff_id:
        flash("Please select an active Sanitation Staff member.", "warning")
        return redirect(request.referrer or url_for("views.admin_dashboard"))
    try:
        priority = request.form.get("priority", "normal")
        req = PickupService.assign_staff(current_user, pickup_id, staff_id, priority=priority)
        flash(f"Assigned {req.request_code} ({req.priority.upper()}) to {req.staff.full_name}.", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error assigning pickup: {exc}", "danger")
    return redirect(request.referrer or url_for("views.admin_dashboard"))


@views_bp.route("/admin/audit-logs")
@admin_required
def admin_audit_logs():
    """Admin-only Audit Logs viewer."""
    logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(100).all()
    return render_template("admin/audit_logs.html", logs=logs, page_title="System Audit Logs")


@views_bp.route("/notifications")
@login_required
def notifications():
    """Role-scoped Notifications Center showing only the current user's notifications."""
    items = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).limit(50).all()
    return render_template("notifications.html", notifications=items, page_title="Notifications")


@views_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def notifications_read_all():
    """Mark all notifications for the current user as read."""
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    flash("All notifications marked as read.", "info")
    return redirect(request.referrer or url_for("views.notifications"))


# -----------------------------------------------------------------------------
# 15. MUNICIPAL ZONE CRUD, ROUTE OPTIMIZATION, PREDICTIVE ANALYTICS, QR & LEADERBOARD
# -----------------------------------------------------------------------------

@views_bp.route("/zones")
@admin_required
def admin_zones():
    """Admin Municipal Zone Management (Create, Edit, Delete, Staff & Bin counts)."""
    zones = Zone.query.order_by(Zone.name).all()
    staff_members = User.query.filter_by(role="staff", is_active=True).order_by(User.full_name).all()
    return render_template("admin/zones.html", zones=zones, staff_members=staff_members, page_title="Municipal Zones")


@views_bp.route("/zones/<int:zone_id>/edit", methods=["POST"])
@admin_required
def edit_zone(zone_id):
    """Update Municipal Zone details."""
    try:
        zone = BinService.update_zone(zone_id, request.form)
        AuditService.log(current_user, "update_zone", "zone", zone.id, f"Updated {zone.name}")
        flash(f"Zone '{zone.name}' updated.", "success")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error updating zone: {exc}", "danger")
    return redirect(url_for("views.admin_zones"))


@views_bp.route("/zones/<int:zone_id>/delete", methods=["POST"])
@admin_required
def delete_zone(zone_id):
    """Delete an empty Municipal Zone."""
    try:
        zname = BinService.delete_zone(zone_id)
        AuditService.log(current_user, "delete_zone", "zone", zone_id, f"Deleted {zname}")
        flash(f"Zone '{zname}' deleted.", "info")
    except Exception as exc:
        db.session.rollback()
        flash(f"Error deleting zone: {exc}", "danger")
    return redirect(url_for("views.admin_zones"))


@views_bp.route("/admin/routes")
@staff_required
def route_optimization():
    """Greedy nearest-neighbor shortest-path route optimization across high-fill bins (>=70%)."""
    from app.services.bin_service import _haversine_km
    high_bins = Bin.query.options(joinedload(Bin.zone)).filter(Bin.current_fill_level >= 70.0).all()
    remaining = list(high_bins)
    ordered = []
    total_km = 0.0
    if remaining:
        remaining.sort(key=lambda b: b.current_fill_level, reverse=True)
        ordered.append(remaining.pop(0))
        while remaining:
            cur = ordered[-1]
            best_idx = min(range(len(remaining)), key=lambda i: _haversine_km(cur.latitude, cur.longitude, remaining[i].latitude, remaining[i].longitude))
            total_km += _haversine_km(cur.latitude, cur.longitude, remaining[best_idx].latitude, remaining[best_idx].longitude)
            ordered.append(remaining.pop(best_idx))

    route_coords = [[b.latitude, b.longitude] for b in ordered]
    return render_template(
        "admin/routes.html",
        ordered_bins=ordered,
        route_coords=route_coords,
        total_km=round(total_km, 2),
        page_title="Route Optimization",
    )


@views_bp.route("/admin/predictive")
@admin_required
def predictive_analytics():
    """Predictive overflow & waste generation forecast using real DB bin fill levels & zone trends."""
    bins = Bin.query.options(joinedload(Bin.zone)).order_by(Bin.current_fill_level.desc()).all()
    forecasts = []
    for b in bins:
        remaining_pct = max(0.0, 100.0 - b.current_fill_level)
        # Estimate hourly fill velocity from capacity & current fill; >=85% is critical
        est_rate_per_hr = 3.5 if b.waste_type in ("organic", "general") else 2.2
        hours_left = round(max(0.5, remaining_pct / est_rate_per_hr), 1)
        risk = "Critical" if b.current_fill_level >= 85 or hours_left <= 4 else ("High" if b.current_fill_level >= 70 else "Normal")
        forecasts.append({"bin": b, "hours_left": hours_left, "risk": risk})

    return render_template("admin/predictive.html", forecasts=forecasts, page_title="Predictive Analytics")


@views_bp.route("/staff/pickups/<int:pickup_id>/verify-qr", methods=["POST"])
@staff_only_required
def staff_verify_qr(pickup_id):
    """Verify Citizen pickup QR token before/during collection completion."""
    req = PickupRequest.query.get_or_404(pickup_id)
    if req.staff_id != current_user.id:
        flash("You are only authorized to verify QR codes for your assigned tasks.", "danger")
        return redirect(url_for("views.staff_dashboard"))

    submitted_qr = (request.form.get("qr_token") or "").strip().upper()
    if not req.qr_token or submitted_qr != req.qr_token.upper():
        flash(f"Invalid QR Token for {req.request_code}. Please check the citizen's QR code.", "danger")
        return redirect(url_for("views.staff_dashboard"))

    req.qr_verified = True
    req.qr_verified_at = datetime.utcnow()
    if req.status == "assigned":
        req.status = "accepted"
        req.accepted_at = datetime.utcnow()
    db.session.commit()
    AuditService.log(current_user, "verify_pickup_qr", "pickup_request", req.id, f"QR verified for {req.request_code}")
    flash(f"QR Token verified for {req.request_code}!", "success")
    return redirect(url_for("views.staff_dashboard"))


@views_bp.route("/citizen/pickups/<int:pickup_id>/qr.png")
@citizen_required
def citizen_pickup_qr(pickup_id):
    """Generate and return a PNG QR code for the Citizen's own pickup request."""
    req = PickupRequest.query.get_or_404(pickup_id)
    if req.citizen_id != current_user.id:
        return jsonify({"error": "Forbidden"}), 403
    if not req.qr_token:
        import secrets
        req.qr_token = f"ECOQR-{secrets.token_hex(4).upper()}"
        db.session.commit()
    import qrcode
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(f"{req.request_code}|{req.qr_token}")
    qr.make(fit=True)
    img = qr.make_image(fill_color="#064e3b", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return Response(buf.getvalue(), mimetype="image/png")


@views_bp.route("/citizen/leaderboard")
@citizen_required
def citizen_leaderboard():
    """Eco-Points leaderboard removed; redirect to Citizen Dashboard."""
    return redirect(url_for("views.citizen_dashboard"))


# -----------------------------------------------------------------------------
# 11. ROLE-PROTECTED LIVE CHART.JS & LEAFLET MAP JSON ENDPOINTS
# -----------------------------------------------------------------------------

def _classify_bin_status(bin_obj: Bin) -> str:
    """Map Bin status and fill level into standardized NORMAL/WARNING/FULL/MAINTENANCE."""
    if bin_obj.status in ("maintenance", "offline"):
        return "MAINTENANCE"
    fill = float(bin_obj.current_fill_level or 0.0)
    if fill >= 95.0:
        return "FULL"
    if fill >= 80.0:
        return "WARNING"
    return "NORMAL"


def _serialize_map_bin(bin_obj: Bin) -> dict:
    """Serialize a SmartBin for Leaflet map rendering."""
    ts = bin_obj.last_reading_at or bin_obj.updated_at or bin_obj.created_at
    return {
        "id": bin_obj.id,
        "bin_code": bin_obj.bin_code,
        "name": bin_obj.name,
        "waste_type": bin_obj.waste_type,
        "fill_level": round(float(bin_obj.current_fill_level or 0.0), 1),
        "status": _classify_bin_status(bin_obj),
        "raw_status": bin_obj.status,
        "latitude": bin_obj.latitude,
        "longitude": bin_obj.longitude,
        "zone_name": bin_obj.zone.name if bin_obj.zone else "Unassigned",
        "last_updated": ts.strftime("%d %b %Y, %H:%M UTC") if ts else "N/A",
    }


def _last_n_month_keys(n: int = 6) -> list:
    """Return ordered list of (YYYY-MM, 'Mon YYYY') tuples for the last n months."""
    now = datetime.utcnow()
    year, month = now.year, now.month
    keys = []
    for _ in range(n):
        dt = datetime(year, month, 1)
        keys.append((dt.strftime("%Y-%m"), dt.strftime("%b %Y")))
        month -= 1
        if month == 0:
            month = 12
            year -= 1
    keys.reverse()
    return keys


@views_bp.route("/admin/api/charts")
@login_required
@role_required("admin")
def admin_api_charts():
    """Live Chart.js aggregations for Admin Dashboard (PostgreSQL/SQLAlchemy)."""
    # 1. Waste category distribution summing actual_weight_kg from completed pickups
    cat_rows = (
        db.session.query(
            PickupRequest.waste_category,
            func.sum(func.coalesce(PickupRequest.actual_weight_kg, 0.0)),
        )
        .filter(PickupRequest.status == "completed")
        .group_by(PickupRequest.waste_category)
        .all()
    )
    waste_categories = {
        "labels": [str(r[0]).replace("_", " ").title() for r in cat_rows if (r[1] or 0) > 0],
        "values": [round(float(r[1] or 0.0), 2) for r in cat_rows if (r[1] or 0) > 0],
    }

    # 2. Monthly collection trend (last 6 months of completed pickups)
    month_keys = _last_n_month_keys(6)
    month_totals = {k: 0.0 for k, _ in month_keys}
    cutoff = datetime.strptime(month_keys[0][0] + "-01", "%Y-%m-%d")
    completed_pickups = PickupRequest.query.filter(
        PickupRequest.status == "completed",
        func.coalesce(PickupRequest.completed_at, PickupRequest.created_at) >= cutoff,
    ).all()
    for p in completed_pickups:
        dt = p.completed_at or p.created_at
        if dt:
            mk = dt.strftime("%Y-%m")
            if mk in month_totals:
                month_totals[mk] += float(p.actual_weight_kg or 0.0)

    has_monthly_data = any(v > 0 for v in month_totals.values())
    monthly_trend = {
        "labels": [label for _, label in month_keys] if has_monthly_data else [],
        "values": [round(month_totals[k], 2) for k, _ in month_keys] if has_monthly_data else [],
    }

    # 3. Zone-wise waste volume (kg) & pending requests (JOIN Zone)
    zone_rows = (
        db.session.query(
            Zone.name,
            func.sum(
                case(
                    (PickupRequest.status == "completed", func.coalesce(PickupRequest.actual_weight_kg, 0.0)),
                    else_=0.0,
                )
            ),
            func.sum(
                case(
                    (PickupRequest.status.in_(["pending", "assigned", "accepted", "in_progress"]), 1),
                    else_=0,
                )
            ),
        )
        .join(PickupRequest, PickupRequest.zone_id == Zone.id)
        .group_by(Zone.id, Zone.name)
        .order_by(Zone.name.asc())
        .all()
    )
    zone_stats = {
        "labels": [r[0] for r in zone_rows],
        "completed_kg": [round(float(r[1] or 0.0), 2) for r in zone_rows],
        "pending_requests": [int(r[2] or 0) for r in zone_rows],
    }

    # 4. Smart Bin status breakdown (NORMAL, WARNING >=80%, FULL >=95%, MAINTENANCE)
    bin_counts = {"NORMAL": 0, "WARNING": 0, "FULL": 0, "MAINTENANCE": 0}
    all_bins = Bin.query.all()
    for b in all_bins:
        bin_counts[_classify_bin_status(b)] += 1

    # 5. Segregation compliance (SEGREGATED vs MIXED) from ClassificationLog
    mixed_cats = {"general", "trash", "mixed", "reject"}
    logs = db.session.query(ClassificationLog.predicted_category).all()
    segregated_count = 0
    mixed_count = 0
    for (cat,) in logs:
        if (cat or "").strip().lower() in mixed_cats:
            mixed_count += 1
        else:
            segregated_count += 1

    return jsonify({
        "waste_categories": waste_categories,
        "monthly_trend": monthly_trend,
        "zone_stats": zone_stats,
        "bin_status": bin_counts,
        "segregation": {
            "SEGREGATED": segregated_count,
            "MIXED": mixed_count,
        },
    })


@views_bp.route("/citizen/api/charts")
@login_required
@role_required("citizen")
def citizen_api_charts():
    """Live Chart.js aggregations for the logged-in Citizen only."""
    # 1. Personal waste scanned by category (AI ClassificationLog)
    scan_rows = (
        db.session.query(ClassificationLog.predicted_category, func.count(ClassificationLog.id))
        .filter(ClassificationLog.user_id == current_user.id)
        .group_by(ClassificationLog.predicted_category)
        .all()
    )
    scanned_categories = {
        "labels": [str(r[0]).replace("_", " ").title() for r in scan_rows],
        "values": [int(r[1]) for r in scan_rows],
    }

    # 2. Monthly personal recycling contribution (actual_weight_kg)
    month_keys = _last_n_month_keys(6)
    month_kg = {k: 0.0 for k, _ in month_keys}
    cutoff = datetime.strptime(month_keys[0][0] + "-01", "%Y-%m-%d")

    my_completed = PickupRequest.query.filter(
        PickupRequest.citizen_id == current_user.id,
        PickupRequest.status == "completed",
        func.coalesce(PickupRequest.completed_at, PickupRequest.created_at) >= cutoff,
    ).all()
    for p in my_completed:
        dt = p.completed_at or p.created_at
        if dt:
            mk = dt.strftime("%Y-%m")
            if mk in month_kg:
                month_kg[mk] += float(p.actual_weight_kg or 0.0)

    has_monthly = any(v > 0 for v in month_kg.values())
    monthly_recycling = {
        "labels": [label for _, label in month_keys] if has_monthly else [],
        "weight_kg": [round(month_kg[k], 2) for k, _ in month_keys] if has_monthly else [],
    }

    return jsonify({
        "scanned_categories": scanned_categories,
        "monthly_recycling": monthly_recycling,
    })


@views_bp.route("/staff/api/charts")
@login_required
@role_required("staff")
def staff_api_charts():
    """Live Chart.js weekly Completed vs Pending assigned tasks for logged-in Staff."""
    now = datetime.utcnow()
    week_start = now - timedelta(days=7)

    completed_pickups = PickupRequest.query.filter(
        PickupRequest.staff_id == current_user.id,
        PickupRequest.status == "completed",
        func.coalesce(PickupRequest.completed_at, PickupRequest.updated_at, PickupRequest.created_at) >= week_start,
    ).count()

    completed_collections = CollectionRecord.query.filter(
        CollectionRecord.staff_id == current_user.id,
        CollectionRecord.status == "completed",
        func.coalesce(CollectionRecord.collected_at, CollectionRecord.updated_at, CollectionRecord.created_at) >= week_start,
    ).count()

    pending_pickups = PickupRequest.query.filter(
        PickupRequest.staff_id == current_user.id,
        PickupRequest.status.in_(["assigned", "accepted", "in_progress"]),
    ).count()

    pending_collections = CollectionRecord.query.filter(
        CollectionRecord.staff_id == current_user.id,
        CollectionRecord.status.in_(["scheduled", "in_progress"]),
    ).count()

    completed_count = completed_pickups + completed_collections
    pending_count = pending_pickups + pending_collections
    has_data = (completed_count + pending_count) > 0

    # Shift metrics for logged-in staff only
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_completed_reqs = PickupRequest.query.filter(
        PickupRequest.staff_id == current_user.id,
        PickupRequest.status == "completed",
        func.coalesce(PickupRequest.completed_at, PickupRequest.updated_at) >= today_start,
    ).all()
    today_completed_cols = CollectionRecord.query.filter(
        CollectionRecord.staff_id == current_user.id,
        CollectionRecord.status == "completed",
        func.coalesce(CollectionRecord.collected_at, CollectionRecord.updated_at) >= today_start,
    ).all()

    shift_weight_kg = round(
        sum(float(r.actual_weight_kg or r.estimated_weight_kg or 0.0) for r in today_completed_reqs)
        + sum(float(c.waste_weight_kg or 0.0) for c in today_completed_cols),
        2,
    )
    res_minutes = [
        (r.completed_at - (r.accepted_at or r.created_at)).total_seconds() / 60.0
        for r in today_completed_reqs
        if r.completed_at and (r.accepted_at or r.created_at)
    ]
    avg_resolution_min = round(sum(res_minutes) / len(res_minutes), 1) if res_minutes else None

    return jsonify({
        "weekly_tasks": {
            "labels": ["Completed", "Pending / Active"] if has_data else [],
            "values": [completed_count, pending_count] if has_data else [],
        },
        "shift_metrics": {
            "completed_today": len(today_completed_reqs) + len(today_completed_cols),
            "assigned_active": pending_count,
            "shift_weight_kg": shift_weight_kg,
            "avg_resolution_min": avg_resolution_min,
        },
    })


@views_bp.route("/admin/api/map-data")
@login_required
@role_required("admin")
def admin_api_map_data():
    """All SmartBin locations plus active PickupRequest pins for Admin Leaflet map."""
    bins_list = (
        Bin.query.options(joinedload(Bin.zone))
        .filter(Bin.latitude.isnot(None), Bin.longitude.isnot(None))
        .all()
    )
    active_pickups = (
        PickupRequest.query.options(joinedload(PickupRequest.zone))
        .filter(
            PickupRequest.status.in_(["pending", "assigned", "accepted", "in_progress"]),
            PickupRequest.latitude.isnot(None),
            PickupRequest.longitude.isnot(None),
        )
        .all()
    )
    staff_users = (
        User.query.filter(
            User.role == "staff",
            User.is_active == True,
            User.last_lat.isnot(None),
            User.last_lng.isnot(None),
        )
        .all()
    )
    return jsonify({
        "bins": [_serialize_map_bin(b) for b in bins_list],
        "pickups": [
            {
                "id": p.id,
                "request_code": p.request_code,
                "waste_category": p.waste_category,
                "status": p.status.upper(),
                "priority": (p.priority or "normal").upper(),
                "address": p.address,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "zone_name": p.zone.name if p.zone else "Unassigned",
            }
            for p in active_pickups
        ],
        "staff_locations": [
            {
                "id": s.id,
                "full_name": s.full_name,
                "shift_status": s.shift_status or "on_duty",
                "latitude": s.last_lat,
                "longitude": s.last_lng,
                "last_gps_at": s.last_gps_at.strftime("%d %b %Y, %H:%M UTC") if s.last_gps_at else "N/A",
            }
            for s in staff_users
        ],
    })


@views_bp.route("/citizen/api/nearby-bins")
@login_required
@role_required("citizen")
def citizen_api_nearby_bins():
    """Active SmartBin coordinates for Citizen Smart Bin Locator."""
    bins_list = (
        Bin.query.options(joinedload(Bin.zone))
        .filter(
            Bin.status != "offline",
            Bin.latitude.isnot(None),
            Bin.longitude.isnot(None),
        )
        .all()
    )
    return jsonify({
        "bins": [_serialize_map_bin(b) for b in bins_list],
    })


@views_bp.route("/staff/api/assigned-route")
@login_required
@role_required("staff")
def staff_api_assigned_route():
    """Assigned pickup coordinates + zone bins ordered for Staff route display."""
    priority_rank = {"urgent": 0, "high": 1, "normal": 2}
    assigned_pickups = (
        PickupRequest.query.options(joinedload(PickupRequest.zone))
        .filter(
            PickupRequest.staff_id == current_user.id,
            PickupRequest.status.in_(["assigned", "accepted", "in_progress"]),
            PickupRequest.latitude.isnot(None),
            PickupRequest.longitude.isnot(None),
        )
        .order_by(PickupRequest.preferred_date.asc())
        .all()
    )
    assigned_pickups.sort(key=lambda p: (priority_rank.get(p.priority or "normal", 2), p.preferred_date or datetime.max))

    bins_query = Bin.query.options(joinedload(Bin.zone)).filter(
        Bin.latitude.isnot(None),
        Bin.longitude.isnot(None),
    )
    if current_user.zone_id:
        bins_query = bins_query.filter(Bin.zone_id == current_user.zone_id)
    zone_bins = bins_query.all()

    return jsonify({
        "pickups": [
            {
                "id": p.id,
                "request_code": p.request_code,
                "waste_category": p.waste_category,
                "status": p.status.upper(),
                "priority": (p.priority or "normal").upper(),
                "address": p.address,
                "latitude": p.latitude,
                "longitude": p.longitude,
                "zone_name": p.zone.name if p.zone else "Assigned Zone",
            }
            for p in assigned_pickups
        ],
        "bins": [_serialize_map_bin(b) for b in zone_bins],
    })


@views_bp.route("/citizen/api/ml-forecast")
@login_required
@role_required("citizen")
def citizen_api_ml_forecast():
    """Personalized Recycling Forecast (scikit-learn Ridge) for logged-in Citizen."""
    return jsonify(MLAnalyticsService.forecast_citizen_recycling(current_user.id))


@views_bp.route("/staff/api/ml-insights")
@login_required
@role_required("staff")
def staff_api_ml_insights():
    """Zone Bin Overflow Prediction (RandomForestRegressor) + Smart Route Priority Scoring."""
    overflow = MLAnalyticsService.predict_zone_bin_overflow(current_user.zone_id)
    ranked_tasks = MLAnalyticsService.rank_staff_tasks(current_user)
    return jsonify({
        "overflow_forecast": overflow,
        "ranked_tasks": ranked_tasks,
    })


@views_bp.route("/staff/api/location", methods=["POST"])
@login_required
@role_required("staff")
def staff_api_location():
    """Persist live driver GPS coordinates and timestamp in PostgreSQL."""
    data = request.get_json(silent=True) or {}
    try:
        lat = float(data.get("latitude"))
        lng = float(data.get("longitude"))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid GPS coordinates"}), 400
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
        return jsonify({"error": "GPS coordinates out of valid range"}), 400
    current_user.last_lat = lat
    current_user.last_lng = lng
    current_user.last_gps_at = datetime.utcnow()
    db.session.commit()
    return jsonify({
        "success": True,
        "latitude": lat,
        "longitude": lng,
        "last_gps_at": current_user.last_gps_at.isoformat(),
    })


@views_bp.route("/staff/api/shift-status", methods=["POST"])
@login_required
@role_required("staff")
def staff_api_shift_status():
    """Persist Staff Shift Status (on_duty, on_break, off_duty) in PostgreSQL."""
    data = request.get_json(silent=True) or {}
    status = (data.get("shift_status") or "").strip().lower()
    if status not in ("on_duty", "on_break", "off_duty"):
        return jsonify({"error": "Invalid shift status"}), 400
    current_user.shift_status = status
    db.session.commit()
    return jsonify({"success": True, "shift_status": status})


@views_bp.route("/admin/api/ml-insights")
@login_required
@role_required("admin")
def admin_api_ml_insights():
    """City-wide 7-day demand forecast, IsolationForest anomaly queue, and Model Health telemetry."""
    return jsonify({
        "demand_forecast": MLAnalyticsService.forecast_city_demand(),
        "anomaly_fraud": MLAnalyticsService.detect_anomalies_and_fraud(),
    })
