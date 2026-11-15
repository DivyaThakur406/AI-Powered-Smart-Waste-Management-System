from functools import wraps
from flask import flash, redirect, url_for, request, jsonify, abort
from flask_login import current_user


def is_api_request():
    """Detect whether incoming request expects JSON response."""
    return (
        request.path.startswith("/api/")
        or request.is_json
        or request.headers.get("Accept") == "application/json"
    )


def admin_required(f):
    """Enforce administrator role. Unauthenticated -> 401/login; non-admin -> 403."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            if is_api_request():
                return jsonify({
                    "error": "Unauthorized",
                    "message": "Authentication required to access administrative resource.",
                    "status_code": 401
                }), 401
            flash("Please sign in with administrator credentials to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.path))

        if current_user.role != "admin":
            if is_api_request():
                return jsonify({
                    "error": "Forbidden",
                    "message": "Administrative privileges required.",
                    "status_code": 403
                }), 403
            flash("Access denied: Administrative privileges required to perform this action.", "danger")
            return redirect(url_for("views.dashboard")), 403
        return f(*args, **kwargs)
    return decorated_function


def staff_required(f):
    """Enforce sanitation staff or administrator role."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            if is_api_request():
                return jsonify({
                    "error": "Unauthorized",
                    "message": "Authentication required to access sanitation staff resource.",
                    "status_code": 401
                }), 401
            flash("Please sign in with staff credentials to access this page.", "warning")
            return redirect(url_for("auth.login", next=request.path))

        if current_user.role not in ["staff", "admin"]:
            if is_api_request():
                return jsonify({
                    "error": "Forbidden",
                    "message": "Sanitation staff or administrator privileges required.",
                    "status_code": 403
                }), 403
            flash("Access denied: Sanitation staff privileges required.", "danger")
            return redirect(url_for("views.dashboard")), 403
        return f(*args, **kwargs)
    return decorated_function


def citizen_required(f):
    """Enforce citizen role (or logged in user)."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated:
            if is_api_request():
                return jsonify({
                    "error": "Unauthorized",
                    "message": "Authentication required to access citizen portal.",
                    "status_code": 401
                }), 401
            flash("Please sign in to access your citizen dashboard.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function
