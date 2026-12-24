from functools import wraps
from flask import flash, redirect, url_for, request, jsonify, render_template
from flask_login import current_user


def is_api_request():
    """Detect whether incoming request expects JSON response."""
    return (
        request.path.startswith("/api/")
        or "/api/" in request.path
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
            return render_template(
                "errors/error.html",
                error_code=403,
                error_title="Access Denied (Administrator Only)",
                error_message="Your account does not have municipal administrator privileges to perform this action.",
                error_icon="bi-shield-lock",
            ), 403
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
            return render_template(
                "errors/error.html",
                error_code=403,
                error_title="Access Denied (Staff Authorization Required)",
                error_message="This operational console is restricted to authorized municipal sanitation staff and administrators.",
                error_icon="bi-shield-exclamation",
            ), 403
        return f(*args, **kwargs)
    return decorated_function


def role_required(*allowed_roles, error_title="Access Denied", error_message=None):
    """Strict role-based authorization decorator restricting access to exact allowed roles."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                if is_api_request():
                    return jsonify({
                        "error": "Unauthorized",
                        "message": "Authentication required to access this resource.",
                        "status_code": 401
                    }), 401
                flash("Please sign in to access this page.", "warning")
                return redirect(url_for("auth.login", next=request.path))

            if current_user.role not in allowed_roles:
                msg = error_message or f"This resource is restricted to {', '.join(r.capitalize() for r in allowed_roles)} accounts."
                if is_api_request():
                    return jsonify({
                        "error": "Forbidden",
                        "message": msg,
                        "status_code": 403
                    }), 403
                return render_template(
                    "errors/error.html",
                    error_code=403,
                    error_title=error_title,
                    error_message=msg,
                    error_icon="bi-shield-lock",
                ), 403
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def staff_only_required(f):
    """Enforce strictly sanitation staff role (blocks admin and citizen from staff-only dashboard)."""
    return role_required(
        "staff",
        error_title="Access Denied (Sanitation Staff Only)",
        error_message="This Field Operations Portal is reserved for Sanitation Staff accounts."
    )(f)


def citizen_required(f):
    """Enforce strictly citizen role (blocks admin and staff from citizen-only portal)."""
    return role_required(
        "citizen",
        error_title="Access Denied (Citizen Portal Only)",
        error_message="This Eco Portal is reserved for registered Citizen accounts."
    )(f)
