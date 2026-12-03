import os
import sys
import getpass
import argparse
from pathlib import Path

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.models import db, User, Zone


def setup_admin():
    """Secure Administrator Provisioning Script without exposing hardcoded production credentials."""
    parser = argparse.ArgumentParser(description="Securely provision Master Administrator for ECO-SMART.")
    parser.add_argument("--username", help="Administrator username")
    parser.add_argument("--email", help="Administrator email address")
    parser.add_argument("--full-name", help="Full name of administrator")
    parser.add_argument("--password", help="Administrator password (or pass via ADMIN_PASSWORD env var)")
    parser.add_argument("--force", action="store_true", help="Allow adding another admin if one already exists")

    args = parser.parse_args()
    env = os.getenv("FLASK_ENV", "development")
    app = create_app(env)

    with app.app_context():
        print("\n" + "=" * 65)
        print(" [ECO-SMART] Master Administrator Provisioning")
        print("=" * 65)

        existing_admin = User.query.filter_by(role="admin").first()
        if existing_admin and not args.force:
            print(f" [!] An administrator account ('{existing_admin.username}') already exists.")
            print("     Use --force flag if you intend to provision an additional administrator.\n")
            return

        # 1. Resolve Username
        username = args.username or os.getenv("ADMIN_USERNAME")
        if not username:
            username = input(" Enter Admin Username (default: admin): ").strip() or "admin"

        valid_u, err_u = User.validate_username(username)
        if not valid_u:
            print(f" [ERROR] {err_u}")
            sys.exit(1)

        # 2. Resolve Full Name
        full_name = args.full_name or os.getenv("ADMIN_FULL_NAME")
        if not full_name:
            full_name = input(" Enter Full Name (e.g. Dr. Eleanor Vance): ").strip() or "Master Administrator"

        # 3. Resolve Email
        email = args.email or os.getenv("ADMIN_EMAIL")
        if not email:
            email = input(" Enter Admin Email (e.g. admin@ecosmart.gov): ").strip()

        valid_e, err_e = User.validate_email(email)
        if not valid_e:
            print(f" [ERROR] {err_e}")
            sys.exit(1)

        # 4. Resolve Password (Masked with getpass if not passed via CLI/ENV)
        password = args.password or os.getenv("ADMIN_PASSWORD")
        if not password:
            while True:
                password = getpass.getpass(" Enter Master Password (min 8 chars, letter + digit): ")
                valid_p, err_p = User.validate_password(password)
                if not valid_p:
                    print(f" [ERROR] {err_p}")
                    continue
                confirm = getpass.getpass(" Confirm Master Password: ")
                if password != confirm:
                    print(" [ERROR] Passwords do not match. Please try again.")
                    continue
                break
        else:
            valid_p, err_p = User.validate_password(password)
            if not valid_p:
                print(f" [ERROR] {err_p}")
                sys.exit(1)

        # 5. Check duplicate
        dup = User.query.filter((User.username == username) | (User.email == email)).first()
        if dup:
            print(f" [ERROR] A user with username '{username}' or email '{email}' already exists.")
            sys.exit(1)

        # 6. Create User
        first_zone = Zone.query.first()
        admin_user = User(
            username=username,
            email=email,
            full_name=full_name,
            role="admin",
            zone_id=first_zone.id if first_zone else None,
            is_active=True,
        )
        admin_user.set_password(password)
        db.session.add(admin_user)
        db.session.commit()

        print("\n [SUCCESS] Master Administrator account successfully provisioned!")
        print(f"  * Username : {admin_user.username}")
        print(f"  * Email    : {admin_user.email}")
        print(f"  * Role     : {admin_user.role.upper()}")
        print("  * Password : [SECURELY HASHED WITH WERKZEUG SCRYPT/PBKDF2]")
        print("=" * 65 + "\n")


if __name__ == "__main__":
    setup_admin()
