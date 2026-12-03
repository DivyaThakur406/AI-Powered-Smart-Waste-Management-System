import os
import logging
from flask import Flask, jsonify, request
from flask_login import LoginManager
from config import config_by_name
from app.models import db, User, Alert

login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please sign in to access this page."
login_manager.login_message_category = "info"


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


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
    ]
    for directory in upload_dirs:
        if directory:
            directory.mkdir(parents=True, exist_ok=True)

    # Initialize database
    db.init_app(app)

    # Initialize authentication manager
    login_manager.init_app(app)

    # Context processor for global template variables
    @app.context_processor
    def inject_global_data():
        try:
            open_alerts_count = Alert.query.filter(Alert.status.in_(["open", "acknowledged"])).count()
        except Exception:
            open_alerts_count = 0
        return {
            "current_year": 2026,
            "open_alerts_count": open_alerts_count,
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
    @app.errorhandler(404)
    def handle_404(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found", "status_code": 404}), 404
        return "Page not found (404)", 404

    @app.errorhandler(500)
    def handle_500(err):
        app.logger.error(f"Internal server error: {err}")
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error", "status_code": 500}), 500
        return "Internal server error (500)", 500

    # Auto-initialize database tables in application context
    with app.app_context():
        db.create_all()

    return app
