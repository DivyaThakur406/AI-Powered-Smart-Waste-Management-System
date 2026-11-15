import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory of the project
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables from .env file
load_dotenv(BASE_DIR / ".env")


class Config:
    """Base configuration with default settings."""
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-ecosmart-2026-fallback")
    
    # SQLAlchemy configuration
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_RECORD_QUERIES = True
    
    # Base uploads folder
    UPLOAD_FOLDER = BASE_DIR / os.getenv("UPLOAD_FOLDER", "app/static/uploads")
    CLASSIFICATION_UPLOADS = UPLOAD_FOLDER / "classifications"
    REPORT_UPLOADS = UPLOAD_FOLDER / "reports"
    
    # Max file upload size (default 16MB)
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH", 16 * 1024 * 1024))
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    
    # Smart Bin Alert Thresholds (in percentage)
    ALERT_NEAR_FULL_THRESHOLD = float(os.getenv("ALERT_NEAR_FULL_THRESHOLD", 70.0))
    ALERT_OVERFLOW_THRESHOLD = float(os.getenv("ALERT_OVERFLOW_THRESHOLD", 85.0))
    ALERT_BATTERY_LOW_THRESHOLD = float(os.getenv("ALERT_BATTERY_LOW_THRESHOLD", 20.0))
    
    # AI Model Parameters
    AI_MODEL_PATH = BASE_DIR / os.getenv("AI_MODEL_PATH", "app/ml/weights/waste_classifier.keras")
    AI_CONFIDENCE_THRESHOLD = float(os.getenv("AI_CONFIDENCE_THRESHOLD", 0.60))
    
    # Geolocation defaults
    DEFAULT_LATITUDE = float(os.getenv("DEFAULT_LATITUDE", 12.9716))
    DEFAULT_LONGITUDE = float(os.getenv("DEFAULT_LONGITUDE", 77.5946))


class DevelopmentConfig(Config):
    """Development environment configuration."""
    DEBUG = True
    TESTING = False
    
    # SQLite local development database with auto-created directory and absolute POSIX path
    data_dir = BASE_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    _db_env = os.getenv("DATABASE_URL")
    if not _db_env or _db_env.startswith("sqlite:///data/"):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(data_dir / 'ecosmart.db').resolve().as_posix()}"
    else:
        SQLALCHEMY_DATABASE_URI = _db_env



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
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    
    @classmethod
    def init_app(cls, app):
        Config.init_app(app) if hasattr(Config, "init_app") else None
        # Ensure secret key is strictly specified in production
        assert os.getenv("SECRET_KEY"), "SECRET_KEY must be provided in production!"


config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
