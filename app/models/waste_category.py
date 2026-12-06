from datetime import datetime
from app.models import db


class WasteCategory(db.Model):
    """Reference waste category with segregation instructions, disposal guidance, and environmental impact."""
    __tablename__ = "waste_categories"

    id = db.Column(db.Integer, primary_key=True)
    slug = db.Column(db.String(40), unique=True, nullable=False, index=True)
    display_name = db.Column(db.String(80), nullable=False)
    bin_color = db.Column(db.String(40), nullable=False)  # 'Green', 'Blue', 'Red', 'Gray'
    examples = db.Column(db.Text, nullable=False)
    segregation_instructions = db.Column(db.Text, nullable=False)
    disposal_recommendations = db.Column(db.Text, nullable=False)
    environmental_impact = db.Column(db.Text, nullable=False)
    provenance = db.Column(db.String(20), nullable=False, default="PUBLIC_SOURCE")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "slug": self.slug,
            "display_name": self.display_name,
            "bin_color": self.bin_color,
            "examples": self.examples,
            "segregation_instructions": self.segregation_instructions,
            "disposal_recommendations": self.disposal_recommendations,
            "environmental_impact": self.environmental_impact,
            "provenance": self.provenance,
        }

    def __repr__(self) -> str:
        return f"<WasteCategory {self.slug} [{self.bin_color}]>"
