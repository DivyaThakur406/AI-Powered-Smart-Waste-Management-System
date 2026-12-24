import os
import hmac
import secrets
import logging
from flask import Flask, jsonify, request, session, render_template, abort
from flask_login import LoginManager, current_user
from config import config_by_name
from app.models import db, User, Alert, Notification

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to access this page."
login_manager.login_message_category = "info"


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


def generate_csrf_token() -> str:
    """Generate or return the per-session CSRF protection token."""
    if "_csrf_token" not in session:
        session["_csrf_token"] = secrets.token_urlsafe(32)
    return session["_csrf_token"]


@login_manager.unauthorized_handler
def unauthorized_callback():
    """Return JSON 401 for API endpoints and redirect to login for HTML pages."""
    from flask import redirect, url_for, flash
    if (
        request.path.startswith("/api/")
        or request.is_json
        or request.headers.get("Accept") == "application/json"
    ):
        return jsonify({
            "error": "Unauthorized",
            "message": "Authentication required to access this resource.",
            "status_code": 401
        }), 401

    flash("Please sign in to access this page.", "warning")
    return redirect(url_for("auth.login", next=request.path))



def create_app(config_name: str = None) -> Flask:
    """Application factory for ECO-SMART Flask backend."""
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "development")

    app = Flask(__name__)
    config_obj = config_by_name.get(config_name, config_by_name["development"])
    app.config.from_object(config_obj)
    app.config["ENV_NAME"] = config_name

    # Configure logging
    logging.basicConfig(
        level=logging.DEBUG if app.config.get("DEBUG") else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Ensure upload and storage directories exist
    upload_dirs = [
        app.config.get("UPLOAD_FOLDER"),
        app.config.get("CLASSIFICATION_UPLOADS"),
        app.config.get("REPORT_UPLOADS"),
        app.config.get("COLLECTION_UPLOADS"),
    ]
    for directory in upload_dirs:
        if directory:
            directory.mkdir(parents=True, exist_ok=True)

    # Initialize database
    db.init_app(app)
    with app.app_context():
        try:
            db.create_all()
            from sqlalchemy import inspect as sa_inspect, text as sa_text
            cols = {c["name"] for c in sa_inspect(db.engine).get_columns("users")}
            if "address" not in cols:
                db.session.execute(sa_text("ALTER TABLE users ADD COLUMN address VARCHAR(255)"))
                db.session.commit()
            if "eco_points" not in cols:
                db.session.execute(sa_text("ALTER TABLE users ADD COLUMN eco_points INTEGER NOT NULL DEFAULT 0"))
                db.session.commit()
            if "shift_status" not in cols:
                db.session.execute(sa_text("ALTER TABLE users ADD COLUMN shift_status VARCHAR(20) NOT NULL DEFAULT 'on_duty'"))
                db.session.commit()
            if "last_lat" not in cols:
                db.session.execute(sa_text("ALTER TABLE users ADD COLUMN last_lat FLOAT"))
                db.session.commit()
            if "last_lng" not in cols:
                db.session.execute(sa_text("ALTER TABLE users ADD COLUMN last_lng FLOAT"))
                db.session.commit()
            if "last_gps_at" not in cols:
                db.session.execute(sa_text("ALTER TABLE users ADD COLUMN last_gps_at DATETIME"))
                db.session.commit()
            pr_cols = {c["name"] for c in sa_inspect(db.engine).get_columns("pickup_requests")}
            if "priority" not in pr_cols:
                db.session.execute(sa_text("ALTER TABLE pickup_requests ADD COLUMN priority VARCHAR(20) NOT NULL DEFAULT 'normal'"))
                db.session.commit()
            if "qr_token" not in pr_cols:
                db.session.execute(sa_text("ALTER TABLE pickup_requests ADD COLUMN qr_token VARCHAR(32)"))
                db.session.commit()
            if "qr_verified" not in pr_cols:
                db.session.execute(sa_text("ALTER TABLE pickup_requests ADD COLUMN qr_verified BOOLEAN NOT NULL DEFAULT 0"))
                db.session.commit()
            if "qr_verified_at" not in pr_cols:
                db.session.execute(sa_text("ALTER TABLE pickup_requests ADD COLUMN qr_verified_at DATETIME"))
                db.session.commit()
            for col_name, col_def in [
                ("completion_pin", "VARCHAR(8)"),
                ("pin_verified", "BOOLEAN NOT NULL DEFAULT 0"),
                ("proof_lat", "FLOAT"),
                ("proof_lng", "FLOAT"),
                ("distance_from_target_m", "FLOAT"),
                ("proof_sha256", "VARCHAR(64)"),
                ("proof_phash", "VARCHAR(32)"),
                ("proof_authenticity_score", "FLOAT"),
                ("proof_authenticity_label", "VARCHAR(40)"),
                ("proof_authenticity_reasons", "TEXT"),
                ("proof_predicted_category", "VARCHAR(50)"),
                ("needs_admin_review", "BOOLEAN NOT NULL DEFAULT 0"),
            ]:
                if col_name not in pr_cols:
                    db.session.execute(sa_text(f"ALTER TABLE pickup_requests ADD COLUMN {col_name} {col_def}"))
                    db.session.commit()
            cl_cols = {c["name"] for c in sa_inspect(db.engine).get_columns("classification_logs")}
            for col_name, col_def in [
                ("image_sha256", "VARCHAR(64)"),
                ("image_phash", "VARCHAR(32)"),
                ("authenticity_score", "FLOAT"),
                ("authenticity_label", "VARCHAR(40)"),
                ("authenticity_reasons", "TEXT"),
                ("needs_admin_review", "BOOLEAN NOT NULL DEFAULT 0"),
                ("capture_latitude", "FLOAT"),
                ("capture_longitude", "FLOAT"),
                ("capture_timestamp", "DATETIME"),
            ]:
                if col_name not in cl_cols:
                    db.session.execute(sa_text(f"ALTER TABLE classification_logs ADD COLUMN {col_name} {col_def}"))
                    db.session.commit()
            for tbl in ("zones", "bins", "pickup_requests", "notifications"):
                t_cols = {c["name"] for c in sa_inspect(db.engine).get_columns(tbl)}
                if "provenance" not in t_cols:
                    db.session.execute(sa_text(f"ALTER TABLE {tbl} ADD COLUMN provenance VARCHAR(20) NOT NULL DEFAULT 'USER_SUBMITTED'"))
                    db.session.commit()
            from app.services.seed_service import ensure_reference_data_seeded
            ensure_reference_data_seeded(seed_demo_infra=(not app.testing and app.debug))
        except Exception:
            db.session.rollback()

    # Initialize authentication manager
    login_manager.init_app(app)

    # Expose CSRF token helper globally in Jinja templates
    app.jinja_env.globals["csrf_token"] = generate_csrf_token

    # Enforce CSRF Protection on state-changing requests
    @app.before_request
    def verify_csrf_token():
        if not app.config.get("WTF_CSRF_ENABLED", True):
            return
        if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
            return
        # Allow stateless hardware IoT telemetry ingestion using X-API-Key
        if request.path.startswith("/api/v1/bins/") and request.path.endswith("/telemetry") and request.headers.get("X-API-Key"):
            return

        session_token = session.get("_csrf_token")
        submitted_token = (
            request.form.get("csrf_token")
            or request.headers.get("X-CSRF-Token")
            or request.headers.get("X-CSRFToken")
        )
        if not session_token or not submitted_token or not hmac.compare_digest(str(session_token), str(submitted_token)):
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Invalid or missing CSRF token", "status_code": 400}), 400
            abort(400, description="Security validation failed: missing or invalid CSRF token. Please refresh the page and try again.")

    # Context processor for global template variables
    @app.context_processor
    def inject_global_data():
        try:
            open_alerts_count = Alert.query.filter(Alert.status.in_(["open", "acknowledged"])).count()
        except Exception:
            open_alerts_count = 0
        try:
            unread_notifications_count = (
                Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
                if current_user.is_authenticated
                else 0
            )
        except Exception:
            unread_notifications_count = 0
        demo_roles = {}
        if app.debug:
            try:
                demo_roles = {
                    "admin": User.query.filter_by(role="admin", is_active=True).first() is not None,
                    "staff": User.query.filter_by(role="staff", is_active=True).first() is not None,
                    "citizen": User.query.filter_by(role="citizen", is_active=True).first() is not None,
                }
            except Exception:
                demo_roles = {}
        return {
            "current_year": 2026,
            "open_alerts_count": open_alerts_count,
            "unread_notifications_count": unread_notifications_count,
            "demo_roles": demo_roles,
        }

    # Register blueprints
    from app.routes.api import api_bp
    from app.routes.auth import auth_bp
    from app.routes.views import views_bp

    app.register_blueprint(api_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(views_bp)

    # Production Reverse Proxy Support
    if not app.debug and not app.testing:
        try:
            from werkzeug.middleware.proxy_fix import ProxyFix
            app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
        except Exception:
            pass

    # Security Headers
    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    # Error Handlers
    @app.errorhandler(400)
    def handle_400(err):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": str(getattr(err, "description", "Bad request")), "status_code": 400}), 400
        return render_template(
            "errors/error.html",
            error_code=400,
            error_title="Bad Request",
            error_message=getattr(err, "description", "Your request could not be validated. Please refresh and try again."),
            error_icon="bi-exclamation-triangle",
        ), 400

    @app.errorhandler(403)
    def handle_403(err):
        if request.path.startswith("/api/") or request.is_json:
            return jsonify({"error": "Forbidden", "status_code": 403}), 403
        return render_template(
            "errors/error.html",
            error_code=403,
            error_title="Access Denied",
            error_message="You do not have permission to access this resource.",
            error_icon="bi-shield-lock",
        ), 403

    @app.errorhandler(404)
    def handle_404(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found", "status_code": 404}), 404
        return render_template(
            "errors/error.html",
            error_code=404,
            error_title="Page Not Found",
            error_message="The requested page or telemetry endpoint does not exist.",
            error_icon="bi-compass",
        ), 404

    @app.errorhandler(413)
    def handle_413(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Uploaded file exceeds 16 MB size limit", "status_code": 413}), 413
        return render_template(
            "errors/error.html",
            error_code=413,
            error_title="File Too Large",
            error_message="The uploaded file exceeds the maximum allowed 16 MB limit.",
            error_icon="bi-file-earmark-x",
        ), 413

    @app.errorhandler(500)
    def handle_500(err):
        app.logger.error(f"Internal server error: {err}")
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error", "status_code": 500}), 500
        return render_template(
            "errors/error.html",
            error_code=500,
            error_title="Internal Server Error",
            error_message="An unexpected system error occurred. Our diagnostics team has logged the incident.",
            error_icon="bi-bug",
        ), 500

    # Auto-initialize database tables in application context
    with app.app_context():
        db.create_all()

    return app
