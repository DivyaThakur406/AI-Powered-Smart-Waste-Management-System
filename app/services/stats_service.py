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
        }

    @staticmethod
    def get_staff_dashboard_stats(user):
        """Retrieve assigned tasks, zone bins, and history for sanitation staff."""
        zone_id = user.zone_id
        # Bins in staff's assigned zone (or all bins if no specific zone)
        zone_bins = Bin.query.filter_by(zone_id=zone_id).all() if zone_id else Bin.query.all()
        
        # Collections specifically assigned to this staff or open dispatches
        assigned_collections = CollectionRecord.query.filter(
            (CollectionRecord.staff_id == user.id) &
            (CollectionRecord.status.in_(["scheduled", "in_progress"]))
        ).order_by(CollectionRecord.scheduled_date.asc()).all()

        # Overflow/Near full alerts in staff's zone
        alert_query = Alert.query.filter(Alert.status.in_(["open", "acknowledged"]))
        if zone_id:
            alert_query = alert_query.filter_by(zone_id=zone_id)
        overflow_alerts = alert_query.order_by(Alert.severity.desc(), Alert.triggered_at.desc()).limit(6).all()

        # Collection history completed by this staff
        collection_history = CollectionRecord.query.filter_by(
            staff_id=user.id,
            status="completed"
        ).order_by(CollectionRecord.collected_at.desc()).limit(8).all()

        return {
            "zone_bins": zone_bins,
            "assigned_collections": assigned_collections,
            "overflow_alerts": overflow_alerts,
            "collection_history": collection_history,
            "total_completed": len(collection_history),
            "pending_count": len(assigned_collections),
        }

    @staticmethod
    def get_citizen_dashboard_stats(user):
        """Retrieve citizen scans, nearby bins, and guidelines."""
        # Citizen classification logs
        user_scans = ClassificationLog.query.filter_by(user_id=user.id).order_by(
            ClassificationLog.created_at.desc()
        ).limit(6).all() if user else []

        # Nearby smart bins (active receptacles)
        nearby_bins = Bin.query.filter(Bin.status != "offline").order_by(
            Bin.current_fill_level.asc()
        ).limit(8).all()

        # User submitted incident reports
        my_reports = Report.query.filter_by(user_id=user.id).order_by(
            Report.created_at.desc()
        ).all() if user else []

        return {
            "user_scans": user_scans,
            "nearby_bins": nearby_bins,
            "my_reports": my_reports,
            "total_scans": len(user_scans),
        }
