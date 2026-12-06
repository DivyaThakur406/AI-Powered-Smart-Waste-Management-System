from datetime import datetime, timedelta
from sqlalchemy import func
from sqlalchemy.orm import joinedload
from app.models import (
    db,
    Bin,
    ClassificationLog,
    CollectionRecord,
    Alert,
    Report,
    User,
    Zone,
    PickupRequest,
    Notification,
    AuditLog,
)


class StatsService:
    """Aggregates and metrics calculation service for Admin, Staff, and Citizen dashboards."""

    @staticmethod
    def get_admin_dashboard_stats():
        """Retrieve all KPIs, chart series, and lists required for the Admin Dashboard."""
        total_bins = Bin.query.count()
        overflowing_bins = Bin.query.filter(Bin.current_fill_level >= 85.0).count()
        nearly_full_bins = Bin.query.filter(
            Bin.current_fill_level >= 70.0,
            Bin.current_fill_level < 85.0
        ).count()
        normal_bins = max(0, total_bins - (overflowing_bins + nearly_full_bins))

        total_classifications = ClassificationLog.query.count()
        total_pending_collections = CollectionRecord.query.filter(
            CollectionRecord.status.in_(["scheduled", "in_progress"])
        ).count()

        # 1. Waste Category Distribution (for Chart.js doughnut)
        cat_counts = (
            db.session.query(Bin.waste_type, func.count(Bin.id))
            .group_by(Bin.waste_type)
            .all()
        )
        cat_dict = {"organic": 0, "recyclable": 0, "hazardous": 0, "general": 0}
        for c, count in cat_counts:
            if c in cat_dict:
                cat_dict[c] = count

        category_distribution = {
            "labels": ["Organic (Green)", "Recyclable (Blue)", "Hazardous (Red)", "General (Gray)"],
            "data": [
                cat_dict["organic"],
                cat_dict["recyclable"],
                cat_dict["hazardous"],
                cat_dict["general"],
            ],
            "colors": ["#10b981", "#3b82f6", "#ef4444", "#6b7280"],
        }

        # 2. Weekly Waste Classification Trend (last 7 days for Chart.js line)
        days = []
        class_counts = []
        today = datetime.utcnow().date()
        for i in range(6, -1, -1):
            target_date = today - timedelta(days=i)
            day_label = target_date.strftime("%a (%d %b)")
            days.append(day_label)
            
            day_count = ClassificationLog.query.filter(
                func.date(ClassificationLog.created_at) == target_date
            ).count()
            class_counts.append(day_count)

        weekly_chart = {
            "labels": days,
            "data": class_counts,
        }

        # 3. Bin Fill-Level Distribution Chart (Chart.js bar chart)
        bins_all = Bin.query.all()
        level_buckets = {
            "0-49% (Low)": 0,
            "50-69% (Medium)": 0,
            "70-84% (Near Full)": 0,
            "85-100% (Overflow)": 0,
        }
        for b in bins_all:
            if b.current_fill_level < 50.0:
                level_buckets["0-49% (Low)"] += 1
            elif b.current_fill_level < 70.0:
                level_buckets["50-69% (Medium)"] += 1
            elif b.current_fill_level < 85.0:
                level_buckets["70-84% (Near Full)"] += 1
            else:
                level_buckets["85-100% (Overflow)"] += 1

        fill_level_chart = {
            "labels": list(level_buckets.keys()),
            "data": list(level_buckets.values()),
            "colors": ["#10b981", "#0284c7", "#f59e0b", "#ef4444"],
        }

        # 4. Recent Activity Log (aggregated across classifications, pickups, and reports)
        activities = []
        for log in ClassificationLog.query.order_by(ClassificationLog.created_at.desc()).limit(4).all():
            activities.append({
                "type": "classification",
                "icon": "bi-cpu",
                "badge": "badge-emerald",
                "title": f"AI Waste Classified: {log.predicted_category.capitalize()}",
                "detail": f"Confidence: {log.confidence_score * 100:.1f}% -> {log.recommended_bin_type}",
                "time": log.created_at.strftime("%H:%M - %d %b"),
                "timestamp": log.created_at,
            })
        for col in CollectionRecord.query.order_by(CollectionRecord.created_at.desc()).limit(3).all():
            activities.append({
                "type": "collection",
                "icon": "bi-truck",
                "badge": "badge-primary",
                "title": f"Collection {col.status.capitalize()}: {col.bin.bin_code if col.bin else 'Bin'}",
                "detail": f"Staff: {col.staff.full_name if col.staff else 'Unassigned'}",
                "time": col.created_at.strftime("%H:%M - %d %b"),
                "timestamp": col.created_at,
            })
        for rep in Report.query.order_by(Report.created_at.desc()).limit(3).all():
            activities.append({
                "type": "report",
                "icon": "bi-flag",
                "badge": "badge-danger",
                "title": f"Incident Reported: {rep.report_type.capitalize()}",
                "detail": rep.description[:50] + ("..." if len(rep.description) > 50 else ""),
                "time": rep.created_at.strftime("%H:%M - %d %b"),
                "timestamp": rep.created_at,
            })
        activities.sort(key=lambda x: x["timestamp"], reverse=True)

        # 5. Recent Alerts
        recent_alerts = Alert.query.order_by(Alert.triggered_at.desc()).limit(5).all()

        # 6. Collection Priority List (Top bins needing pickup)
        priority_bins = (
            Bin.query.options(joinedload(Bin.zone))
            .filter(Bin.current_fill_level >= 70.0)
            .order_by(Bin.current_fill_level.desc())
            .limit(5)
            .all()
        )

        # 7. Recently Registered Smart Receptacles (all statuses, newest first)
        recent_bins = (
            Bin.query.options(joinedload(Bin.zone))
            .order_by(Bin.created_at.desc(), Bin.id.desc())
            .limit(8)
            .all()
        )

        # 8. Role-specific Admin Control Panel Metrics
        total_citizens = User.query.filter_by(role="citizen").count()
        total_active_staff = User.query.filter_by(role="staff", is_active=True).count()
        bin_collected_kg = (
            db.session.query(func.sum(CollectionRecord.waste_weight_kg))
            .filter(CollectionRecord.status == "completed")
            .scalar() or 0.0
        )
        pickup_collected_kg = (
            db.session.query(func.sum(PickupRequest.actual_weight_kg))
            .filter(PickupRequest.status == "completed")
            .scalar() or 0.0
        )
        total_waste_collected_kg = round(float(bin_collected_kg) + float(pickup_collected_kg), 1)

        pending_pickups_count = PickupRequest.query.filter_by(status="pending").count()
        assigned_pickups_count = PickupRequest.query.filter(PickupRequest.status.in_(["assigned", "accepted", "in_progress"])).count()
        completed_pickups_count = PickupRequest.query.filter_by(status="completed").count()

        all_pickups = (
            PickupRequest.query.options(joinedload(PickupRequest.citizen), joinedload(PickupRequest.staff), joinedload(PickupRequest.zone))
            .order_by(PickupRequest.created_at.desc())
            .limit(15)
            .all()
        )
        staff_members = User.query.filter_by(role="staff", is_active=True).order_by(User.full_name).all()
        recent_citizens = User.query.filter_by(role="citizen").order_by(User.created_at.desc()).limit(6).all()
        recent_staff = User.query.filter_by(role="staff").order_by(User.created_at.desc()).limit(6).all()
        recent_complaints = Report.query.options(joinedload(Report.user), joinedload(Report.zone)).order_by(Report.created_at.desc()).limit(6).all()
        recent_audit_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(8).all()
        zones = Zone.query.order_by(Zone.name).all()

        return {
            "total_bins": total_bins,
            "normal_bins": normal_bins,
            "nearly_full_bins": nearly_full_bins,
            "overflowing_bins": overflowing_bins,
            "total_classifications": total_classifications,
            "total_pending_collections": total_pending_collections,
            "category_distribution": category_distribution,
            "weekly_chart": weekly_chart,
            "fill_level_chart": fill_level_chart,
            "recent_activity": activities[:6],
            "recent_alerts": recent_alerts,
            "priority_bins": priority_bins,
            "recent_bins": recent_bins,
            "total_citizens": total_citizens,
            "total_active_staff": total_active_staff,
            "total_waste_collected_kg": total_waste_collected_kg,
            "pending_pickups_count": pending_pickups_count,
            "assigned_pickups_count": assigned_pickups_count,
            "completed_pickups_count": completed_pickups_count,
            "all_pickups": all_pickups,
            "staff_members": staff_members,
            "recent_citizens": recent_citizens,
            "recent_staff": recent_staff,
            "recent_complaints": recent_complaints,
            "recent_audit_logs": recent_audit_logs,
            "zones": zones,
        }

    @staticmethod
    def get_staff_dashboard_stats(user):
        """Retrieve assigned tasks, zone bins, pickup requests, and daily/monthly stats for sanitation staff."""
        zone_id = user.zone_id
        zone_bins = Bin.query.filter_by(zone_id=zone_id).all() if zone_id else Bin.query.all()

        assigned_collections = CollectionRecord.query.filter(
            (CollectionRecord.staff_id == user.id) &
            (CollectionRecord.status.in_(["scheduled", "in_progress"]))
        ).order_by(CollectionRecord.scheduled_date.asc()).all()

        alert_query = Alert.query.filter(Alert.status.in_(["open", "acknowledged"]))
        if zone_id:
            alert_query = alert_query.filter_by(zone_id=zone_id)
        overflow_alerts = alert_query.order_by(Alert.severity.desc(), Alert.triggered_at.desc()).limit(6).all()

        collection_history = CollectionRecord.query.filter_by(
            staff_id=user.id,
            status="completed"
        ).order_by(CollectionRecord.collected_at.desc()).limit(8).all()

        # Staff PickupRequests assigned by Admin
        pending_pickups = (
            PickupRequest.query.options(joinedload(PickupRequest.citizen), joinedload(PickupRequest.zone))
            .filter_by(staff_id=user.id, status="assigned")
            .order_by(PickupRequest.preferred_date.asc())
            .all()
        )
        accepted_pickups = (
            PickupRequest.query.options(joinedload(PickupRequest.citizen), joinedload(PickupRequest.zone))
            .filter(PickupRequest.staff_id == user.id, PickupRequest.status.in_(["accepted", "in_progress"]))
            .order_by(PickupRequest.preferred_date.asc())
            .all()
        )
        completed_pickups = (
            PickupRequest.query.options(joinedload(PickupRequest.citizen), joinedload(PickupRequest.zone))
            .filter_by(staff_id=user.id, status="completed")
            .order_by(PickupRequest.completed_at.desc())
            .limit(10)
            .all()
        )

        now = datetime.utcnow()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        today_bins_done = CollectionRecord.query.filter(
            CollectionRecord.staff_id == user.id,
            CollectionRecord.status == "completed",
            CollectionRecord.collected_at >= today_start,
        ).count()
        today_pickups_done = PickupRequest.query.filter(
            PickupRequest.staff_id == user.id,
            PickupRequest.status == "completed",
            PickupRequest.completed_at >= today_start,
        ).count()
        month_bins_done = CollectionRecord.query.filter(
            CollectionRecord.staff_id == user.id,
            CollectionRecord.status == "completed",
            CollectionRecord.collected_at >= month_start,
        ).count()
        month_pickups_done = PickupRequest.query.filter(
            PickupRequest.staff_id == user.id,
            PickupRequest.status == "completed",
            PickupRequest.completed_at >= month_start,
        ).count()

        today_kg = (
            (db.session.query(func.sum(CollectionRecord.waste_weight_kg)).filter(
                CollectionRecord.staff_id == user.id, CollectionRecord.status == "completed", CollectionRecord.collected_at >= today_start
            ).scalar() or 0.0)
            + (db.session.query(func.sum(PickupRequest.actual_weight_kg)).filter(
                PickupRequest.staff_id == user.id, PickupRequest.status == "completed", PickupRequest.completed_at >= today_start
            ).scalar() or 0.0)
        )
        month_kg = (
            (db.session.query(func.sum(CollectionRecord.waste_weight_kg)).filter(
                CollectionRecord.staff_id == user.id, CollectionRecord.status == "completed", CollectionRecord.collected_at >= month_start
            ).scalar() or 0.0)
            + (db.session.query(func.sum(PickupRequest.actual_weight_kg)).filter(
                PickupRequest.staff_id == user.id, PickupRequest.status == "completed", PickupRequest.completed_at >= month_start
            ).scalar() or 0.0)
        )

        staff_notifications = Notification.query.filter_by(user_id=user.id).order_by(Notification.created_at.desc()).limit(6).all()

        return {
            "zone_bins": zone_bins,
            "assigned_collections": assigned_collections,
            "overflow_alerts": overflow_alerts,
            "collection_history": collection_history,
            "total_completed": len(collection_history) + len(completed_pickups),
            "pending_count": len(assigned_collections) + len(pending_pickups) + len(accepted_pickups),
            "pending_pickups": pending_pickups,
            "accepted_pickups": accepted_pickups,
            "completed_pickups": completed_pickups,
            "daily_stats": {"count": today_bins_done + today_pickups_done, "weight_kg": round(float(today_kg), 1)},
            "monthly_stats": {"count": month_bins_done + month_pickups_done, "weight_kg": round(float(month_kg), 1)},
            "staff_notifications": staff_notifications,
        }

    @staticmethod
    def get_citizen_dashboard_stats(user):
        """Retrieve citizen scans, pickups, recycling stats, environmental impact, and notifications."""
        user_scans = ClassificationLog.query.filter_by(user_id=user.id).order_by(
            ClassificationLog.created_at.desc()
        ).limit(8).all() if user else []
        total_scans_all = ClassificationLog.query.filter_by(user_id=user.id).count() if user else 0

        nearby_bins = Bin.query.filter(Bin.status != "offline").order_by(
            Bin.current_fill_level.asc()
        ).limit(8).all()

        my_reports = Report.query.filter_by(user_id=user.id).order_by(
            Report.created_at.desc()
        ).limit(8).all() if user else []

        my_pickups = (
            PickupRequest.query.options(joinedload(PickupRequest.staff), joinedload(PickupRequest.zone))
            .filter_by(citizen_id=user.id)
            .order_by(PickupRequest.created_at.desc())
            .all()
        ) if user else []
        active_pickups = [p for p in my_pickups if p.status in ("pending", "assigned", "accepted", "in_progress")]
        pickup_history = [p for p in my_pickups if p.status in ("completed", "cancelled")]

        # Personal recycling statistics & environmental contribution
        recyclable_cats = {"recyclable", "plastic", "paper", "cardboard", "glass", "metal"}
        cat_rows = (
            db.session.query(ClassificationLog.predicted_category, func.count(ClassificationLog.id))
            .filter(ClassificationLog.user_id == user.id)
            .group_by(ClassificationLog.predicted_category)
            .all()
        ) if user else []
        scan_breakdown = {c: n for c, n in cat_rows}
        recyclable_scans = sum(n for c, n in cat_rows if c in recyclable_cats)
        organic_scans = sum(n for c, n in cat_rows if c == "organic")

        completed_pickup_kg = sum((p.actual_weight_kg or p.estimated_weight_kg or 0.0) for p in my_pickups if p.status == "completed")
        # Conservative estimate: 0.4 kg per scanned item + completed pickup kg; ~1.8 kg CO2e saved per kg diverted
        diverted_kg = round(completed_pickup_kg + (recyclable_scans + organic_scans) * 0.4, 1)
        co2_saved_kg = round(diverted_kg * 1.8, 1)
        eco_points = int(total_scans_all * 10 + len([p for p in my_pickups if p.status == "completed"]) * 50 + len(my_reports) * 15)

        my_notifications = Notification.query.filter_by(user_id=user.id).order_by(Notification.created_at.desc()).limit(6).all() if user else []
        zones = Zone.query.order_by(Zone.name).all()

        return {
            "user_scans": user_scans,
            "nearby_bins": nearby_bins,
            "my_reports": my_reports,
            "total_scans": total_scans_all,
            "my_pickups": my_pickups,
            "active_pickups": active_pickups,
            "pickup_history": pickup_history,
            "scan_breakdown": scan_breakdown,
            "recyclable_scans": recyclable_scans,
            "organic_scans": organic_scans,
            "diverted_kg": diverted_kg,
            "co2_saved_kg": co2_saved_kg,
            "eco_points": eco_points,
            "my_notifications": my_notifications,
            "zones": zones,
        }
