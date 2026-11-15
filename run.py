import os
import sys

# Ensure UTF-8 output encoding across Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app import create_app

# Instantiate Flask application using environment or default configuration
env = os.getenv("FLASK_ENV", "development")
app = create_app(env)

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "1") == "1"

    print("\n" + "=" * 65)
    print("  [ECO-SMART] AI-POWERED SMART WASTE MANAGEMENT SYSTEM")
    print("=" * 65)
    print(f"  * Environment   : {env}")
    print(f"  * Server URL    : http://{host}:{port}")
    print(f"  * Health API    : http://{host}:{port}/api/v1/health")
    print(f"  * Database      : SQLite (Local Instance)")
    print("=" * 65 + "\n")


    app.run(host=host, port=port, debug=debug)
