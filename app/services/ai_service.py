import json
import logging
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image
from werkzeug.utils import secure_filename

from app.models import db, ClassificationLog

logger = logging.getLogger(__name__)

CLASSES = [
    "cardboard",
    "glass",
    "hazardous",
    "metal",
    "organic",
    "paper",
    "plastic",
    "trash",
]

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

CATEGORIES_METADATA = {
    "organic": {
        "display_name": "Organic / Biodegradable Waste",
        "stream": "organic",
        "bin_type": "Green Organic Bin",
        "bin_color": "#10b981",
        "badge_class": "bg-success",
        "icon": "bi-apple",
        "decomposition_time": "2 to 6 weeks",
        "tips": [
            "Ideal for municipal composting and biogas production.",
            "Remove all plastic bags, stickers, or cling wrap before binning.",
            "Keep covered to prevent odor and pest attraction.",
        ],
    },
    "plastic": {
        "display_name": "Plastic Recyclable",
        "stream": "recyclable",
        "bin_type": "Blue Recyclable Bin",
        "bin_color": "#3b82f6",
        "badge_class": "bg-primary",
        "icon": "bi-recycle",
        "decomposition_time": "400 to 500 years if landfilled",
        "tips": [
            "Empty and rinse bottles/containers to prevent food contamination.",
            "Crush plastic bottles and replace caps to save bin space.",
            "Do not place soft single-use film bags in rigid plastic recycling.",
        ],
    },
    "paper": {
        "display_name": "Paper Recyclable",
        "stream": "recyclable",
        "bin_type": "Blue Recyclable Bin",
        "bin_color": "#3b82f6",
        "badge_class": "bg-primary",
        "icon": "bi-file-earmark-text",
        "decomposition_time": "2 to 6 weeks",
        "tips": [
            "Keep paper clean and dry before placing in the Blue Recyclable Bin.",
            "Remove plastic window envelopes or heavy spiral bindings.",
            "Greasy or food-soiled paper belongs in Organic or General Waste.",
        ],
    },
    "cardboard": {
        "display_name": "Cardboard Recyclable",
        "stream": "recyclable",
        "bin_type": "Blue Recyclable Bin",
        "bin_color": "#3b82f6",
        "badge_class": "bg-primary",
        "icon": "bi-box-seam",
        "decomposition_time": "2 months",
        "tips": [
            "Flatten all shipping boxes to maximize smart bin capacity.",
            "Remove packing tape, foam inserts, and shipping labels where possible.",
            "Keep dry; wet cardboard cannot be pulped cleanly.",
        ],
    },
    "glass": {
        "display_name": "Glass Recyclable",
        "stream": "recyclable",
        "bin_type": "Blue Recyclable Bin",
        "bin_color": "#38bdf8",
        "badge_class": "bg-info text-dark",
        "icon": "bi-cup-straw",
        "decomposition_time": "1,000,000+ years if landfilled",
        "tips": [
            "Rinse glass bottles and jars thoroughly and remove metal lids.",
            "Do not mix broken ceramics, mirrors, or light bulbs with container glass.",
            "Place gently into the Blue Recyclable Bin to prevent shattering.",
        ],
    },
    "metal": {
        "display_name": "Metal / Aluminum Recyclable",
        "stream": "recyclable",
        "bin_type": "Blue Recyclable Bin",
        "bin_color": "#60a5fa",
        "badge_class": "bg-primary",
        "icon": "bi-nut",
        "decomposition_time": "50 to 200 years if landfilled",
        "tips": [
            "Rinse aluminum and steel food/beverage cans before recycling.",
            "Aluminum can be recycled infinitely with 95% energy savings.",
            "Avoid crushing cans if local sorting equipment uses shape recognition.",
        ],
    },
    "hazardous": {
        "display_name": "Hazardous / E-Waste (Batteries)",
        "stream": "hazardous",
        "bin_type": "Red Hazardous / E-Waste Bin",
        "bin_color": "#ef4444",
        "badge_class": "bg-danger",
        "icon": "bi-exclamation-octagon",
        "decomposition_time": "Indefinite / High Toxicity",
        "tips": [
            "Keep strictly separate from household trash to prevent toxic heavy-metal leaks.",
            "Tape battery terminals before disposal to prevent short-circuit fire hazards.",
            "Deliver to authorized Red Hazardous / E-Waste collection kiosks.",
        ],
    },
    "trash": {
        "display_name": "General / Non-Recyclable Trash",
        "stream": "general",
        "bin_type": "Gray General Waste Bin",
        "bin_color": "#6b7280",
        "badge_class": "bg-secondary",
        "icon": "bi-trash",
        "decomposition_time": "50 to 200 years",
        "tips": [
            "Intended for multi-layer foil wrappers, contaminated packaging, and mixed trash.",
            "Ensure no liquids are leaking from the waste bag.",
            "Use only when item cannot be composted or recycled.",
        ],
    },
}


class AIService:
    """Real MobileNetV2 Transfer Learning Waste Classification Service powered by ONNX Runtime."""

    _session = None
    _metrics = None
    _classes = CLASSES
    _load_attempted = False

    @classmethod
    def get_model(cls):
        """
        Lazy-load trained MobileNetV2 ONNX model (`waste_classifier.onnx`) and metadata.
        Returns None if model file or onnxruntime is unavailable (no fabricated predictions).
        """
        if cls._session is not None:
            return cls._session

        if cls._load_attempted:
            return None

        cls._load_attempted = True
        weights_dir = Path(__file__).resolve().parent.parent / "ml" / "weights"

        model_path = None
        try:
            from flask import current_app
            if current_app and current_app.config.get("AI_MODEL_PATH"):
                cfg_path = Path(current_app.config["AI_MODEL_PATH"])
                if cfg_path.suffix == ".onnx":
                    model_path = cfg_path
        except Exception:
            pass

        if model_path is None:
            model_path = weights_dir / "waste_classifier.onnx"

        metrics_path = weights_dir / "model_metrics.json"
        if metrics_path.exists():
            try:
                cls._metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
                if cls._metrics.get("classes"):
                    cls._classes = list(cls._metrics["classes"])
            except Exception as m_err:
                logger.warning(f"Could not parse model_metrics.json: {m_err}")

        if model_path.exists():
            try:
                import onnxruntime as ort
                cls._session = ort.InferenceSession(
                    str(model_path),
                    providers=["CPUExecutionProvider"],
                )
                logger.info(f"Loaded MobileNetV2 ONNX model from {model_path} ({len(cls._classes)} classes)")
                return cls._session
            except Exception as err:
                logger.error(f"Failed to load ONNX MobileNetV2 model: {err}")
                cls._session = None
        else:
            logger.error(f"MobileNetV2 ONNX model file not found at {model_path}")

        return None

    @classmethod
    def get_runtime_info(cls) -> dict:
        """Return live inference engine availability, architecture, and verified test accuracy."""
        session = cls.get_model()
        metrics = cls._metrics or {}
        test_metrics = metrics.get("test_metrics", {})
        if session is not None:
            return {
                "available": True,
                "engine": "MobileNetV2 Transfer Learning (ONNX Runtime)",
                "classes": cls._classes,
                "input_shape": [1, 3, 224, 224],
                "test_accuracy": round(float(test_metrics.get("accuracy", 0.0)) * 100, 2) if test_metrics else None,
                "macro_f1": round(float(test_metrics.get("macro_f1", 0.0)) * 100, 2) if test_metrics else None,
            }
        return {
            "available": False,
            "engine": "Model Unavailable",
            "classes": cls._classes,
            "input_shape": [1, 3, 224, 224],
            "test_accuracy": None,
            "macro_f1": None,
        }

    @staticmethod
    def _preprocess_image(pil_img: Image.Image) -> np.ndarray:
        """
        Apply torchvision-equivalent MobileNetV2 preprocessing:
        Resize shortest side to 256 -> CenterCrop(224, 224) -> RGB [0,1] -> ImageNet Normalize -> NCHW.
        """
        img = pil_img.convert("RGB")
        w, h = img.size
        if w < h:
            new_w = 256
            new_h = int(round(h * (256.0 / w)))
        else:
            new_h = 256
            new_w = int(round(w * (256.0 / h)))

        img = img.resize((new_w, new_h), Image.Resampling.BILINEAR)
        left = (new_w - 224) // 2
        top = (new_h - 224) // 2
        img = img.crop((left, top, left + 224, top + 224))

        arr = np.asarray(img, dtype=np.float32) / 255.0
        arr = (arr - IMAGENET_MEAN) / IMAGENET_STD
        # HWC -> CHW -> NCHW
        arr = np.transpose(arr, (2, 0, 1))
        return np.expand_dims(arr, axis=0).astype(np.float32)

    @classmethod
    def classify_saved_image(cls, save_path: Path) -> dict:
        """Run MobileNetV2 ONNX inference on an already-saved image file."""
        session = cls.get_model()
        if session is None:
            raise RuntimeError("AI Classification Model is currently unavailable.")
        with Image.open(str(save_path)) as pil_img:
            input_tensor = cls._preprocess_image(pil_img)
        input_name = session.get_inputs()[0].name
        logits = session.run(None, {input_name: input_tensor})[0][0]
        exp_logits = np.exp(logits - np.max(logits))
        probabilities = exp_logits / np.sum(exp_logits)
        top_idx = int(np.argmax(probabilities))
        predicted_category = cls._classes[top_idx]
        confidence = float(probabilities[top_idx])
        meta = CATEGORIES_METADATA.get(predicted_category, CATEGORIES_METADATA["trash"])
        return {
            "category": predicted_category,
            "stream": meta["stream"],
            "display_name": meta["display_name"],
            "confidence": round(confidence * 100, 1),
        }

    @classmethod
    def classify_image(
        cls,
        file_storage,
        user_id=None,
        notes=None,
        capture_source: str = "upload",
        capture_lat: float = None,
        capture_lng: float = None,
    ) -> dict:
        """
        Validate, preprocess, and classify waste image using genuine MobileNetV2 ONNX inference.
        Raises ValueError for invalid/corrupt images.
        Raises RuntimeError if the trained model is unavailable (no fabricated predictions).
        """
        if not file_storage or file_storage.filename == "":
            raise ValueError("No image file provided.")

        filename = secure_filename(file_storage.filename)
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in {"jpg", "jpeg", "png", "webp"}:
            raise ValueError(f"Unsupported image format (.{ext}). Supported formats: JPG, PNG, WEBP.")

        session = cls.get_model()
        if session is None:
            raise RuntimeError(
                "AI Classification Model is currently unavailable (MobileNetV2 ONNX weights not loaded). "
                "Please run scripts/train_classifier.py or deploy app/ml/weights/waste_classifier.onnx."
            )

        timestamp = int(time.time() * 1000)
        saved_filename = f"scan_{timestamp}_{filename}"

        try:
            from flask import current_app
            if current_app and current_app.config.get("CLASSIFICATION_UPLOADS"):
                upload_folder = Path(current_app.config["CLASSIFICATION_UPLOADS"])
            else:
                base_dir = Path(__file__).resolve().parent.parent
                upload_folder = base_dir / "static" / "uploads" / "classifications"
        except Exception:
            base_dir = Path(__file__).resolve().parent.parent
            upload_folder = base_dir / "static" / "uploads" / "classifications"

        upload_folder.mkdir(parents=True, exist_ok=True)
        save_path = upload_folder / saved_filename

        # Save and verify image integrity with Pillow
        Image.MAX_IMAGE_PIXELS = 25_000_000
        file_storage.save(str(save_path))
        try:
            with Image.open(str(save_path)) as verify_img:
                verify_img.verify()
            with Image.open(str(save_path)) as pil_img:
                input_tensor = cls._preprocess_image(pil_img)
        except Exception as img_err:
            if save_path.exists():
                save_path.unlink()
            raise ValueError(f"Invalid or unreadable image file: {img_err}")

        # Run genuine ONNX Runtime MobileNetV2 inference
        input_name = session.get_inputs()[0].name
        logits = session.run(None, {input_name: input_tensor})[0][0]
        exp_logits = np.exp(logits - np.max(logits))
        probabilities = exp_logits / np.sum(exp_logits)

        top_idx = int(np.argmax(probabilities))
        predicted_category = cls._classes[top_idx]
        confidence = float(probabilities[top_idx])

        # Build top-3 predictions breakdown
        sorted_indices = np.argsort(probabilities)[::-1][:3]
        top_predictions = [
            {
                "category": cls._classes[int(i)],
                "confidence": round(float(probabilities[int(i)]) * 100, 1),
            }
            for i in sorted_indices
        ]

        meta = CATEGORIES_METADATA.get(predicted_category, CATEGORIES_METADATA["trash"])

        from app.services.authenticity_service import verify_image_authenticity
        auth_res = verify_image_authenticity(
            save_path,
            capture_source=capture_source,
            capture_lat=capture_lat,
            capture_lng=capture_lng,
        )

        log_entry = ClassificationLog(
            user_id=user_id,
            image_filename=saved_filename,
            predicted_category=predicted_category,
            confidence_score=confidence,
            recommended_bin_type=meta["bin_type"],
            user_notes=notes,
            image_sha256=auth_res["sha256"],
            image_phash=auth_res["phash"],
            authenticity_score=auth_res["authenticity_score"],
            authenticity_label=auth_res["authenticity_label"],
            authenticity_reasons=auth_res["reasons_text"],
            needs_admin_review=auth_res["needs_admin_review"],
            capture_latitude=capture_lat,
            capture_longitude=capture_lng,
            capture_timestamp=datetime.utcnow() if capture_source == "camera" else None,
        )
        db.session.add(log_entry)
        db.session.commit()

        return {
            "id": log_entry.id,
            "filename": saved_filename,
            "image_url": f"/uploads/classifications/{saved_filename}",
            "category": predicted_category,
            "stream": meta["stream"],
            "display_name": meta["display_name"],
            "bin_type": meta["bin_type"],
            "bin_color": meta["bin_color"],
            "badge_class": meta["badge_class"],
            "icon": meta["icon"],
            "confidence": round(confidence * 100, 1),
            "top_predictions": top_predictions,
            "decomposition_time": meta["decomposition_time"],
            "tips": meta["tips"],
            "authenticity": auth_res,
            "needs_admin_review": auth_res["needs_admin_review"],
            "created_at": log_entry.created_at.strftime("%Y-%m-%d %H:%M"),
        }
