from urllib.parse import urlparse
from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app, session, make_response
from flask_login import login_user, logout_user, login_required, current_user
from app.models import db, User, Zone, AuditLog
from app.utils.rate_limiter import rate_limit

auth_bp = Blueprint("auth", __name__)


def _available_demo_roles() -> dict:
    """Check which roles actually have at least one active account in the database."""
    return {
        "admin": User.query.filter_by(role="admin", is_active=True).first() is not None,
        "staff": User.query.filter_by(role="staff", is_active=True).first() is not None,
        "citizen": User.query.filter_by(role="citizen", is_active=True).first() is not None,
    }


def _clear_auth_session():
    """Clear all authentication & role session state while preserving CSRF token continuity."""
    csrf_token = session.get("_csrf_token")
    logout_user()
    session.clear()
    if csrf_token:
        session["_csrf_token"] = csrf_token


def _redirect_for_role(user):
    """Redirect authenticated user strictly to their own role dashboard."""
    if user.role == "admin":
        return redirect(url_for("views.admin_dashboard"))
    if user.role == "staff":
        return redirect(url_for("views.staff_dashboard"))
    return redirect(url_for("views.citizen_dashboard"))


def _is_next_allowed_for_role(next_path: str, role: str) -> bool:
    """Prevent redirecting a user after login to another role's dashboard."""
    if not next_path:
        return False
    if next_path.startswith("/admin") and role != "admin":
        return False
    if next_path.startswith("/staff") and role != "staff":
        return False
    if next_path.startswith("/citizen") and role != "citizen":
        return False
    if next_path.startswith("/users") and role != "admin":
        return False
    if next_path.startswith("/analytics") and role != "admin":
        return False
    return True


def is_safe_redirect_url(target):
    """Ensure redirection target belongs to the same host to prevent open redirect vulnerabilities."""
    if not target:
        return False
    ref_url = urlparse(request.host_url)
    test_url = urlparse(target)
    return test_url.scheme in ("http", "https") and ref_url.netloc == test_url.netloc or target.startswith("/") and not target.startswith("//")


@auth_bp.route("/setup", methods=["GET", "POST"])
def initial_admin_setup():
    """Secure First-Time Master Administrator Setup Wizard.
    Automatically locks itself once the initial administrator is created."""
    admin_exists = User.query.filter_by(role="admin").first() is not None
    if admin_exists:
        flash("Master administrator account is already configured. First-time setup is disabled.", "warning")
        return redirect(url_for("auth.login"))

    zones = Zone.query.all()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        zone_id = request.form.get("zone_id")

        # 1. Validation
        valid_u, err_u = User.validate_username(username)
        if not valid_u:
            flash(err_u, "danger")
            return render_template("auth/setup.html", zones=zones)

        valid_e, err_e = User.validate_email(email)
        if not valid_e:
            flash(err_e, "danger")
            return render_template("auth/setup.html", zones=zones)

        valid_p, err_p = User.validate_password(password)
        if not valid_p:
            flash(err_p, "danger")
            return render_template("auth/setup.html", zones=zones)

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/setup.html", zones=zones)

        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash("Username or email is already registered.", "danger")
            return render_template("auth/setup.html", zones=zones)

        # 2. Create Master Administrator
        master_admin = User(
            username=username,
            email=email,
            full_name=full_name or "Master Administrator",
            phone=phone,
            role="admin",
            zone_id=int(zone_id) if zone_id else None,
            is_active=True,
        )
        master_admin.set_password(password)
        db.session.add(master_admin)
        db.session.commit()

        login_user(master_admin, remember=True)
        flash("Master Administrator account successfully initialized! System setup is complete.", "success")
        return redirect(url_for("views.admin_dashboard"))

    return render_template("auth/setup.html", zones=zones)


@auth_bp.route("/login", methods=["GET", "POST"])
@auth_bp.route("/login/<portal_role>", methods=["GET", "POST"])
@rate_limit(max_requests=25, window_seconds=60, methods=("POST",))
def login(portal_role=None):
    """Secure authentication view with separate Admin, Citizen, and Staff login portals."""
    if portal_role and portal_role not in ("admin", "staff", "citizen"):
        portal_role = None

    # If no administrator exists in the entire database, guide user to first-time setup
    if User.query.filter_by(role="admin").first() is None:
        flash("No administrator account found. Please initialize the master administrator.", "info")
        return redirect(url_for("auth.initial_admin_setup"))

    selected_portal = (request.form.get("portal_role") or portal_role or request.args.get("role") or "").strip().lower()
    if selected_portal not in ("admin", "staff", "citizen"):
        selected_portal = ""

    # Quick demo evaluation shortcut via query parameter (Development / Testing only)
    quick_role = request.args.get("quick")
    if quick_role in ["admin", "staff", "citizen"]:
        if not current_app.config.get("DEBUG") and not current_app.config.get("TESTING"):
            flash("Quick role sign-in is disabled in production. Please enter your credentials.", "warning")
            return redirect(url_for("auth.login"))
        username_map = {
            "admin": "admin",
            "staff": "staff_john",
            "citizen": "citizen_alice",
        }
        user = User.query.filter_by(username=username_map[quick_role]).first()
        if not user:
            user = User.query.filter_by(role=quick_role, is_active=True).first()
        if user:
            _clear_auth_session()
            login_user(user, remember=True)
            session["user_id"] = user.id
            session["user_role"] = user.role
            flash(f"Welcome, {user.full_name}! Signed in as {user.role.capitalize()}.", "success")
            return _redirect_for_role(user)
        if quick_role == "citizen":
            flash("No active Citizen account exists yet. Please register a Citizen account.", "info")
            return redirect(url_for("auth.register"))
        if quick_role == "staff":
            flash("No active Staff account exists yet. Sign in as Administrator to create a Staff account.", "warning")
            return redirect(url_for("auth.login", portal_role="staff"))
        flash("No active Administrator account exists yet. Complete first-time setup.", "warning")
        return redirect(url_for("auth.initial_admin_setup"))

    # If already authenticated: allow switching if visiting a different /login/<portal_role>, else redirect to own dashboard
    if request.method == "GET" and current_user.is_authenticated:
        if portal_role and current_user.role != portal_role:
            _clear_auth_session()
            flash(f"Signed out previous session. Please sign in with your {portal_role.capitalize()} credentials.", "info")
        else:
            return _redirect_for_role(current_user)

    demo_roles = _available_demo_roles() if current_app.config.get("DEBUG") else {}

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        remember = bool(request.form.get("remember"))

        if not username or not password:
            flash("Please enter both username and password.", "warning")
            return render_template("auth/login.html", selected_portal=selected_portal or "citizen", demo_roles=demo_roles)

        user = User.query.filter(
            (User.username == username) | (User.email == username.lower())
        ).first()

        if user and user.check_password(password):
            if not user.is_active:
                flash("Your account has been deactivated. Please contact municipal administration.", "danger")
                return render_template("auth/login.html", selected_portal=selected_portal or "citizen", demo_roles=demo_roles)

            # Always read actual role from database; validate against selected portal if provided
            db_role = (user.role or "citizen").strip().lower()
            if selected_portal and db_role != selected_portal:
                flash(
                    f"Access denied for {selected_portal.capitalize()} login: this account is registered as {db_role.capitalize()}. "
                    f"Please use the {db_role.capitalize()} Login tab.",
                    "danger",
                )
                return render_template("auth/login.html", selected_portal=db_role, demo_roles=demo_roles)

            # Clear any stale session data from a previous login before establishing the new session
            _clear_auth_session()
            login_user(user, remember=remember)
            session["user_id"] = user.id
            session["user_role"] = db_role

            try:
                db.session.add(AuditLog(
                    actor_id=user.id,
                    actor_username=user.username,
                    actor_role=db_role,
                    action="user_login",
                    target_type="user",
                    target_id=str(user.id),
                    details=f"Signed in via {selected_portal or 'standard'} login",
                    ip_address=request.remote_addr,
                ))
                db.session.commit()
            except Exception:
                db.session.rollback()

            flash(f"Welcome back, {user.full_name}!", "success")

            next_page = request.args.get("next")
            if next_page and is_safe_redirect_url(next_page) and _is_next_allowed_for_role(next_page, db_role):
                return redirect(next_page)
            return _redirect_for_role(user)
        else:
            flash("Invalid username or password. Please verify your credentials.", "danger")

    return render_template("auth/login.html", selected_portal=selected_portal or "citizen", demo_roles=demo_roles)


@auth_bp.route("/register", methods=["GET", "POST"])
@rate_limit(max_requests=15, window_seconds=60, methods=("POST",))
def register():
    """Citizen self-registration view with input validation."""
    if current_user.is_authenticated:
        return redirect(url_for("views.dashboard"))

    zones = Zone.query.all()

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        zone_id = request.form.get("zone_id")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        # 1. Validation
        valid_u, err_u = User.validate_username(username)
        if not valid_u:
            flash(err_u, "danger")
            return render_template("auth/register.html", zones=zones)

        valid_e, err_e = User.validate_email(email)
        if not valid_e:
            flash(err_e, "danger")
            return render_template("auth/register.html", zones=zones)

        valid_p, err_p = User.validate_password(password)
        if not valid_p:
            flash(err_p, "danger")
            return render_template("auth/register.html", zones=zones)

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/register.html", zones=zones)

        if User.query.filter_by(username=username).first():
            flash("Username is already taken. Please choose another.", "danger")
            return render_template("auth/register.html", zones=zones)

        if User.query.filter_by(email=email).first():
            flash("Email address is already registered. Please sign in.", "warning")
            return render_template("auth/register.html", zones=zones)

        # 2. Persist new citizen account
        new_user = User(
            username=username,
            email=email,
            full_name=full_name or username,
            phone=phone,
            role="citizen",
            zone_id=int(zone_id) if zone_id else None,
            is_active=True,
        )
        new_user.set_password(password)
        db.session.add(new_user)
        db.session.commit()

        login_user(new_user)
        flash("Registration successful! Welcome to ECO-SMART.", "success")
        return redirect(url_for("views.citizen_dashboard"))

    return render_template("auth/register.html", zones=zones)


@auth_bp.route("/switch-role/<role>")
def switch_role(role):
    """Fast demonstration switcher between Admin, Staff, and Citizen accounts (Development / Demo only)."""
    from flask import current_app, abort
    if not current_app.config.get("DEBUG") and not current_app.config.get("TESTING"):
        abort(403)

    username_map = {
        "admin": "admin",
        "staff": "staff_john",
        "citizen": "citizen_alice",
    }
    role_key = role.lower()
    target_username = username_map.get(role_key)
    user = None
    if target_username:
        user = User.query.filter_by(username=target_username).first()

    # Fallback to any active account with this role if default username was renamed
    if not user and role_key in ["admin", "staff", "citizen"]:
        user = User.query.filter_by(role=role_key, is_active=True).first()

    if user:
        _clear_auth_session()
        login_user(user, remember=True)
        session["user_id"] = user.id
        session["user_role"] = user.role
        flash(f"Switched session to {user.full_name} ({user.role.capitalize()}).", "info")
        return _redirect_for_role(user)

    if role_key == "staff":
        flash("No active Staff account exists yet. Create a Staff account in User Management first.", "warning")
        if current_user.is_authenticated and current_user.is_admin:
            return redirect(url_for("views.user_management"))
        return redirect(url_for("auth.login", portal_role="staff"))
    if role_key == "citizen":
        flash("No active Citizen account exists yet. Please register a Citizen account.", "info")
        if current_user.is_authenticated and current_user.is_admin:
            return redirect(url_for("views.user_management"))
        return redirect(url_for("auth.register"))

    flash("No active Administrator account exists yet.", "warning")
    return redirect(url_for("auth.login"))


@auth_bp.route("/logout")
@login_required
def logout():
    """Secure sign out clearing Flask session and remember-me cookies."""
    _clear_auth_session()
    flash("You have been signed out safely.", "info")
    resp = make_response(redirect(url_for("auth.login")))
    resp.delete_cookie("remember_token")
    return resp
