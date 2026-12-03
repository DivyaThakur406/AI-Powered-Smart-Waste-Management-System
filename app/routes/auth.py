from urllib.parse import urlparse
from flask import Blueprint, render_template, redirect, url_for, flash, request, current_app
from flask_login import login_user, logout_user, login_required, current_user
from app.models import db, User, Zone

auth_bp = Blueprint("auth", __name__)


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
def login():
    """Secure authentication view with credential validation, role routing, and demo shortcuts."""
    if current_user.is_authenticated:
        return redirect(url_for("views.dashboard"))

    # If no administrator exists in the entire database, guide user to first-time setup
    if User.query.filter_by(role="admin").first() is None:
        flash("No administrator account found. Please initialize the master administrator.", "info")
        return redirect(url_for("auth.initial_admin_setup"))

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
            login_user(user, remember=True)
            flash(f"Welcome, {user.full_name}! Signed in as {user.role.capitalize()}.", "success")
            return redirect(url_for("views.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        remember = bool(request.form.get("remember"))

        if not username or not password:
            flash("Please enter both username and password.", "warning")
            return render_template("auth/login.html")

        user = User.query.filter(
            (User.username == username) | (User.email == username.lower())
        ).first()

        if user and user.check_password(password):
            if not user.is_active:
                flash("Your account has been deactivated. Please contact municipal administration.", "danger")
                return render_template("auth/login.html")

            login_user(user, remember=remember)
            flash(f"Welcome back, {user.full_name}!", "success")

            next_page = request.args.get("next")
            if next_page and is_safe_redirect_url(next_page):
                return redirect(next_page)
            return redirect(url_for("views.dashboard"))
        else:
            flash("Invalid username or password. Please verify your credentials.", "danger")

    return render_template("auth/login.html")


@auth_bp.route("/register", methods=["GET", "POST"])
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
        login_user(user, remember=True)
        flash(f"Switched session to {user.full_name} ({user.role.capitalize()}).", "info")
        return redirect(url_for("views.dashboard"))

    flash("Requested demonstration account not found in database.", "warning")
    return redirect(url_for("views.dashboard"))


@auth_bp.route("/logout")
@login_required
def logout():
    """Secure sign out clearing Flask session."""
    logout_user()
    flash("You have been signed out safely.", "info")
    return redirect(url_for("auth.login"))
