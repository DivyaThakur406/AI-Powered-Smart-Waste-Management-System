from flask_sqlalchemy import SQLAlchemy

# Global SQLAlchemy instance
db = SQLAlchemy()

# Import all models to register with metadata
from app.models.zone import Zone
from app.models.user import User
from app.models.bin import Bin
from app.models.fill_reading import FillReading
from app.models.alert import Alert
from app.models.classification_log import ClassificationLog
from app.models.collection_record import CollectionRecord
from app.models.report import Report

__all__ = [
    "db",
    "Zone",
    "User",
    "Bin",
    "FillReading",
    "Alert",
    "ClassificationLog",
    "CollectionRecord",
    "Report",
]
