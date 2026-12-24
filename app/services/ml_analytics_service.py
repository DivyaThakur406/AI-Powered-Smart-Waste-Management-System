import math
from datetime import datetime, timedelta
from typing import Optional
import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score

from app.models import (
    Bin,
    ClassificationLog,
    CollectionRecord,
    FillReading,
    PickupRequest,
    Zone,
)
from app.services.ai_service import AIService


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute real great-circle distance in kilometers between two GPS coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2.0) ** 2
    return round(2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a)), 2)


class MLAnalyticsService:
    """Real scikit-learn ML models trained on live PostgreSQL/SQLAlchemy records."""

    @staticmethod
    def forecast_citizen_recycling(citizen_id: int) -> dict:
        """
        Citizen Dashboard: Personalized Recycling Forecast (scikit-learn Ridge).
        Requires >= 3 completed pickups in PostgreSQL; never fabricates predictions.
        """
        completed = (
            PickupRequest.query.filter_by(citizen_id=citizen_id, status="completed")
            .order_by(PickupRequest.completed_at.asc(), PickupRequest.created_at.asc())
            .all()
        )
        if len(completed) < 3:
            return {
                "unlocked": False,
                "model": "scikit-learn Ridge",
                "sample_count": len(completed),
                "required_count": 3,
                "message": f"Collect {3 - len(completed)} more completed pickup(s) to unlock your personalized ML recycling forecast.",
            }

        weights = np.array([float(p.actual_weight_kg or p.estimated_weight_kg or 0.0) for p in completed], dtype=np.float64)
        x = np.arange(1, len(weights) + 1, dtype=np.float64).reshape(-1, 1)

        model = Ridge(alpha=1.0)
        model.fit(x, weights)
        preds = model.predict(x)

        mae = float(mean_absolute_error(weights, preds))
        r2 = float(r2_score(weights, preds)) if np.std(weights) > 1e-6 else 1.0

        next_x = np.array([[len(weights) + 1]], dtype=np.float64)
        projected_next_pickup_kg = max(0.5, float(model.predict(next_x)[0]))
        avg_monthly_pickups = max(1.0, len(completed) / max(1.0, ((datetime.utcnow() - (completed[0].created_at or datetime.utcnow())).days / 30.0)))
        projected_monthly_kg = round(projected_next_pickup_kg * min(4.0, avg_monthly_pickups), 2)

        return {
            "unlocked": True,
            "model": "scikit-learn Ridge",
            "sample_count": len(completed),
            "mae": round(mae, 2),
            "r2": round(r2, 3),
            "projected_next_pickup_kg": round(projected_next_pickup_kg, 2),
            "projected_monthly_kg": projected_monthly_kg,
            "trained_at": datetime.utcnow().isoformat(),
        }

    @staticmethod
    def predict_zone_bin_overflow(zone_id: Optional[int] = None) -> dict:
        """
        Staff Dashboard: Bin Overflow Prediction (scikit-learn RandomForestRegressor).
        Predicts hours remaining until each zone bin reaches 80% capacity.
        """
        readings = (
            FillReading.query.order_by(FillReading.bin_id.asc(), FillReading.timestamp.asc())
            .limit(1000)
            .all()
        )
        X_train, y_train = [], []
        prev_by_bin = {}
        for r in readings:
            prev = prev_by_bin.get(r.bin_id)
            if prev is not None:
                dt_hours = (r.timestamp - prev.timestamp).total_seconds() / 3600.0
                dfill = float(r.fill_level) - float(prev.fill_level)
                if 0.05 <= dt_hours <= 168.0 and dfill > 0.0:
                    rate = dfill / dt_hours
                    rem = max(0.0, 80.0 - float(r.fill_level))
                    hrs_to_80 = min(240.0, rem / max(0.2, rate))
                    X_train.append([float(r.fill_level), rate, float(r.timestamp.hour)])
                    y_train.append(hrs_to_80)
            prev_by_bin[r.bin_id] = r

        bins_q = Bin.query
        if zone_id:
            bins_q = bins_q.filter_by(zone_id=zone_id)
        bins = bins_q.all()

        if len(X_train) < 3:
            return {
                "unlocked": False,
                "model": "scikit-learn RandomForestRegressor",
                "sample_count": len(X_train),
                "message": "Insufficient historical fill-rate intervals (< 3) to train overflow regressor.",
                "bins": [],
            }

        X_np = np.array(X_train, dtype=np.float64)
        y_np = np.array(y_train, dtype=np.float64)
        rf = RandomForestRegressor(n_estimators=40, max_depth=6, random_state=42)
        rf.fit(X_np, y_np)
        y_pred = rf.predict(X_np)
        mae = float(mean_absolute_error(y_np, y_pred))
        r2 = float(r2_score(y_np, y_pred)) if np.std(y_np) > 1e-6 else 1.0

        now_hour = float(datetime.utcnow().hour)
        default_rate = float(np.median(X_np[:, 1]))
        predictions = []
        for b in bins:
            fill = float(b.current_fill_level or 0.0)
            if fill >= 80.0:
                hrs = 0.0
            else:
                # Estimate bin's own recent rate if available
                b_reads = FillReading.query.filter_by(bin_id=b.id).order_by(FillReading.timestamp.desc()).limit(2).all()
                b_rate = default_rate
                if len(b_reads) == 2:
                    dt_h = (b_reads[0].timestamp - b_reads[1].timestamp).total_seconds() / 3600.0
                    df = float(b_reads[0].fill_level) - float(b_reads[1].fill_level)
                    if dt_h > 0.05 and df > 0:
                        b_rate = df / dt_h
                hrs = max(0.2, float(rf.predict([[fill, b_rate, now_hour]])[0]))
            predictions.append({
                "bin_id": b.id,
                "bin_code": b.bin_code,
                "current_fill_level": round(fill, 1),
                "predicted_hours_to_80": round(hrs, 1),
            })

        return {
            "unlocked": True,
            "model": "scikit-learn RandomForestRegressor",
            "sample_count": len(X_train),
            "mae": round(mae, 2),
            "r2": round(r2, 3),
            "bins": predictions,
            "trained_at": datetime.utcnow().isoformat(),
        }

    @staticmethod
    def rank_staff_tasks(staff_user, driver_lat: Optional[float] = None, driver_lng: Optional[float] = None) -> list:
        """
        Staff Dashboard: Smart Route Priority Scoring combining priority, wait time,
        zone bin fill pressure, and real Haversine GPS distance.
        """
        dlat = driver_lat if driver_lat is not None else staff_user.last_lat
        dlng = driver_lng if driver_lng is not None else staff_user.last_lng

        tasks = PickupRequest.query.filter(
            PickupRequest.staff_id == staff_user.id,
            PickupRequest.status.in_(["assigned", "accepted", "in_progress"]),
        ).all()

        zone_max_fill = {}
        for b in Bin.query.all():
            z_id = b.zone_id
            zone_max_fill[z_id] = max(zone_max_fill.get(z_id, 0.0), float(b.current_fill_level or 0.0))

        prio_pts = {"urgent": 40.0, "high": 25.0, "normal": 10.0}
        now = datetime.utcnow()
        ranked = []
        for t in tasks:
            wait_hours = max(0.0, (now - (t.created_at or now)).total_seconds() / 3600.0)
            wait_score = min(30.0, wait_hours * 1.0)
            fill_score = zone_max_fill.get(t.zone_id, 50.0) * 0.2
            dist_km = None
            dist_penalty = 0.0
            if dlat is not None and dlng is not None and t.latitude is not None and t.longitude is not None:
                dist_km = haversine_km(dlat, dlng, t.latitude, t.longitude)
                dist_penalty = min(20.0, dist_km * 1.2)
            urgency_score = round(prio_pts.get(t.priority or "normal", 10.0) + wait_score + fill_score - dist_penalty, 1)
            ranked.append({
                "id": t.id,
                "request_code": t.request_code,
                "status": t.status,
                "priority": t.priority or "normal",
                "waste_category": t.waste_category,
                "address": t.address,
                "latitude": t.latitude,
                "longitude": t.longitude,
                "distance_km": dist_km,
                "urgency_score": urgency_score,
            })
        ranked.sort(key=lambda x: x["urgency_score"], reverse=True)
        return ranked

    @staticmethod
    def forecast_city_demand() -> dict:
        """
        Admin Dashboard: City-Wide 7-Day Waste Demand Forecast (scikit-learn RandomForestRegressor).
        """
        completed_pickups = PickupRequest.query.filter_by(status="completed").all()
        completed_cols = CollectionRecord.query.filter_by(status="completed").all()

        daily_totals = {}
        for p in completed_pickups:
            dt = (p.completed_at or p.created_at).date()
            daily_totals[dt] = daily_totals.get(dt, 0.0) + float(p.actual_weight_kg or p.estimated_weight_kg or 0.0)
        for c in completed_cols:
            dt = (c.collected_at or c.scheduled_date).date()
            daily_totals[dt] = daily_totals.get(dt, 0.0) + float(c.waste_weight_kg or 0.0)

        sorted_days = sorted(daily_totals.keys())
        if len(sorted_days) < 4:
            return {
                "unlocked": False,
                "model": "scikit-learn RandomForestRegressor",
                "sample_count": len(sorted_days),
                "message": "Need at least 4 historical collection days to train the 7-day demand forecast.",
                "actual_labels": [d.strftime("%d %b") for d in sorted_days],
                "actual_values": [round(daily_totals[d], 2) for d in sorted_days],
                "forecast_labels": [],
                "forecast_values": [],
            }

        X, y = [], []
        for idx, d in enumerate(sorted_days):
            X.append([float(idx), float(d.weekday()), float(d.day)])
            y.append(daily_totals[d])

        X_np = np.array(X, dtype=np.float64)
        y_np = np.array(y, dtype=np.float64)
        rf = RandomForestRegressor(n_estimators=50, max_depth=6, random_state=42)
        rf.fit(X_np, y_np)
        preds_hist = rf.predict(X_np)
        mae = float(mean_absolute_error(y_np, preds_hist))
        r2 = float(r2_score(y_np, preds_hist)) if np.std(y_np) > 1e-6 else 1.0

        last_day = sorted_days[-1]
        base_idx = len(sorted_days)
        f_labels, f_values = [], []
        for step in range(1, 8):
            fd = last_day + timedelta(days=step)
            pred_val = max(0.0, float(rf.predict([[float(base_idx + step - 1), float(fd.weekday()), float(fd.day)]])[0]))
            f_labels.append(fd.strftime("%d %b"))
            f_values.append(round(pred_val, 2))

        recent_days = sorted_days[-7:]
        return {
            "unlocked": True,
            "model": "scikit-learn RandomForestRegressor",
            "sample_count": len(sorted_days),
            "mae": round(mae, 2),
            "r2": round(r2, 3),
            "actual_labels": [d.strftime("%d %b") for d in recent_days],
            "actual_values": [round(daily_totals[d], 2) for d in recent_days],
            "forecast_labels": f_labels,
            "forecast_values": f_values,
            "trained_at": datetime.utcnow().isoformat(),
        }

    @staticmethod
    def detect_anomalies_and_fraud() -> dict:
        """
        Admin Dashboard: Anomaly & Fraud Detection (scikit-learn IsolationForest)
        plus flagged image authenticity review queue and Model Health telemetry.
        """
        pickups = PickupRequest.query.order_by(PickupRequest.created_at.desc()).limit(300).all()
        features = []
        feature_rows = []
        for p in pickups:
            wt = float(p.actual_weight_kg or p.estimated_weight_kg or 5.0)
            dur_min = 30.0
            if p.accepted_at and p.completed_at:
                dur_min = max(0.1, (p.completed_at - p.accepted_at).total_seconds() / 60.0)
            auth_sc = float(p.proof_authenticity_score if p.proof_authenticity_score is not None else 85.0)
            features.append([wt, dur_min, auth_sc])
            feature_rows.append(p)

        anomaly_ids = set()
        iso_samples = len(features)
        if iso_samples >= 5:
            iso = IsolationForest(contamination=0.15, random_state=42)
            labels = iso.fit_predict(np.array(features, dtype=np.float64))
            for p, lbl in zip(feature_rows, labels):
                if lbl == -1:
                    anomaly_ids.add(p.id)

        flagged_pickups = []
        for p in pickups:
            if p.needs_admin_review or p.status == "PENDING_REVIEW" or p.id in anomaly_ids:
                reasons = []
                if p.proof_authenticity_reasons:
                    reasons.append(p.proof_authenticity_reasons)
                if p.id in anomaly_ids:
                    reasons.append("Statistical outlier detected by IsolationForest (weight/duration/authenticity)")
                flagged_pickups.append({
                    "type": "pickup_proof",
                    "id": p.id,
                    "code": p.request_code,
                    "status": p.status,
                    "user": p.staff.full_name if p.staff else "Staff",
                    "distance_m": p.distance_from_target_m,
                    "predicted_waste_class": p.proof_predicted_category,
                    "authenticity_score": p.proof_authenticity_score,
                    "authenticity_label": p.proof_authenticity_label or ("ANOMALY_OUTLIER" if p.id in anomaly_ids else "PENDING_REVIEW"),
                    "reasons": "; ".join(reasons) or "Flagged for admin review",
                    "created_at": (p.completed_at or p.created_at).strftime("%d %b %Y, %H:%M"),
                })

        flagged_scans = (
            ClassificationLog.query.filter_by(needs_admin_review=True)
            .order_by(ClassificationLog.created_at.desc())
            .limit(20)
            .all()
        )
        flagged_scan_items = [
            {
                "type": "citizen_scan",
                "id": s.id,
                "code": f"SCAN-{s.id}",
                "user": s.user.full_name if s.user else "Citizen",
                "authenticity_score": s.authenticity_score,
                "authenticity_label": s.authenticity_label or "SUSPICIOUS_DOWNLOADED",
                "reasons": s.authenticity_reasons or "Flagged during upload authenticity check",
                "created_at": s.created_at.strftime("%d %b %Y, %H:%M") if s.created_at else "",
            }
            for s in flagged_scans
        ]

        total_scans = ClassificationLog.query.count()
        flagged_total = ClassificationLog.query.filter_by(needs_admin_review=True).count() + PickupRequest.query.filter_by(needs_admin_review=True).count()
        verified_total = max(0, total_scans - ClassificationLog.query.filter_by(needs_admin_review=True).count())

        from pathlib import Path
        rt_info = AIService.get_runtime_info()
        weights_file = Path(__file__).resolve().parent.parent / "ml" / "weights" / "waste_classifier.onnx"
        onnx_exists = weights_file.exists()

        return {
            "isolation_forest_samples": iso_samples,
            "anomaly_count": len(anomaly_ids),
            "review_queue": (flagged_pickups + flagged_scan_items)[:25],
            "model_health": {
                "onnx_model_loaded": bool(rt_info.get("available")),
                "onnx_file_exists": onnx_exists,
                "onnx_model_path": weights_file.name,
                "total_flagged_images": flagged_total,
                "total_verified_images": verified_total,
                "last_evaluated_at": datetime.utcnow().strftime("%d %b %Y, %H:%M UTC"),
            },
        }
