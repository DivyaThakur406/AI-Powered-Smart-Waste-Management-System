import os
import sys

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app import create_app

# Instantiate Flask application using environment or default configuration
env = os.getenv("FLASK_ENV") or os.getenv("FLASK_CONFIG") or os.getenv("ENVIRONMENT", "development")
app = create_app(env)

if __name__ == "__main__":
    # Render and cloud hosting platforms require binding to 0.0.0.0 and dynamic PORT
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 5000))
    is_production = env.lower() in ("production", "prod")
    default_debug = "0" if is_production else "1"
    debug = os.getenv("FLASK_DEBUG", default_debug) == "1"

    db_uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    db_type = "PostgreSQL" if "postgres" in db_uri else "SQLite"

    print("\n" + "=" * 65)
    print("  [ECO-SMART] AI-POWERED SMART WASTE MANAGEMENT SYSTEM")
    print("=" * 65)
    print(f"  * Environment   : {env}")
    print(f"  * Server URL    : http://{host}:{port}")
    print(f"  * Health API    : http://{host}:{port}/api/v1/health")
    print(f"  * Database      : {db_type}")
    print(f"  * Debug Mode    : {debug}")
    print("=" * 65 + "\n")

    app.run(host=host, port=port, debug=debug)
