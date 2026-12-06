import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory of the project
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from .env file
load_dotenv(BASE_DIR / ".env")


def resolve_database_uri(default_sqlite_name: str = "ecosmart.db") -> str:
    """Resolve database URI supporting PostgreSQL on Render (postgres:// -> postgresql://) and local SQLite."""
    db_url = os.getenv("DATABASE_URL", "").strip()
    if db_url:
        # Render and Heroku use postgres://, but SQLAlchemy 1.4+ requires postgresql://
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql://", 1)
        elif db_url.startswith("sqlite:///data/"):
            # Handle relative SQLite path in env var
            data_dir = BASE_DIR / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{(data_dir / default_sqlite_name).resolve().as_posix()}"
        return db_url

    # Fallback to local SQLite database with absolute POSIX path
    data_dir = BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(data_dir / default_sqlite_name).resolve().as_posix()}"


class Config:
    """Base configuration with default settings."""
    SECRET_KEY = os.getenv("SECRET_KEY") or os.getenv("FLASK_SECRET_KEY", "dev-secret-key-ecosmart-2026-fallback")
    
    # SQLAlchemy configuration
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_RECORD_QUERIES = True
    
    # Base uploads folder (supports absolute path for persistent volumes or relative)
    _upload_env = os.getenv("UPLOAD_FOLDER", "app/static/uploads")
    UPLOAD_FOLDER = Path(_upload_env) if Path(_upload_env).is_absolute() else (BASE_DIR / _upload_env)
    CLASSIFICATION_UPLOADS = UPLOAD_FOLDER / "classifications"
    REPORT_UPLOADS = UPLOAD_FOLDER / "reports"
    COLLECTION_UPLOADS = UPLOAD_FOLDER / "collections"
    
    # Max file upload size (default 16MB)
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", 16 * 1024 * 1024))
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

    # Session & Security Settings
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 86400  # 24 hours
    WTF_CSRF_ENABLED = True
    
    # Smart Bin Alert Thresholds (in percentage)
    ALERT_NEAR_FULL_THRESHOLD = float(os.getenv("ALERT_NEAR_FULL_THRESHOLD", 70.0))
    ALERT_OVERFLOW_THRESHOLD = float(os.getenv("ALERT_OVERFLOW_THRESHOLD", 85.0))
    ALERT_BATTERY_LOW_THRESHOLD = float(os.getenv("ALERT_BATTERY_LOW_THRESHOLD", 20.0))
    
    # AI Model Parameters
    AI_MODEL_PATH = BASE_DIR / os.getenv("AI_MODEL_PATH", "app/ml/weights/waste_classifier.onnx")
    AI_CONFIDENCE_THRESHOLD = float(os.getenv("AI_CONFIDENCE_THRESHOLD", 0.60))
    
    # Geolocation defaults
    DEFAULT_LATITUDE = float(os.getenv("DEFAULT_LATITUDE", 12.9716))
    DEFAULT_LONGITUDE = float(os.getenv("DEFAULT_LONGITUDE", 77.5946))


class DevelopmentConfig(Config):
    """Development environment configuration."""
    DEBUG = True
    TESTING = False
    SQLALCHEMY_DATABASE_URI = resolve_database_uri("ecosmart.db")


class TestingConfig(Config):
    """Testing environment configuration."""
    DEBUG = False
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False


class ProductionConfig(Config):
    """Production environment configuration."""
    DEBUG = False
    TESTING = False
    SQLALCHEMY_DATABASE_URI = resolve_database_uri("ecosmart.db")
    SECRET_KEY = os.getenv("SECRET_KEY") or os.getenv("FLASK_SECRET_KEY", "prod-secret-key-ecosmart-fallback-token-replace-in-env")
    SESSION_COOKIE_SECURE = bool(os.getenv("SESSION_COOKIE_SECURE", "false").lower() in ("true", "1", "yes"))

    @classmethod
    def init_app(cls, app):
        Config.init_app(app) if hasattr(Config, "init_app") else None
        if not os.getenv("SECRET_KEY"):
            app.logger.warning("[SECURITY WARNING] SECRET_KEY is not set in environment variables! Using default fallback. Set SECRET_KEY in Render dashboard.")


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
