import os
import time
import logging
from pathlib import Path
from werkzeug.utils import secure_filename
from PIL import Image
import numpy as np

from app.models import db, ClassificationLog

logger = logging.getLogger(__name__)

CATEGORIES_METADATA = {
    "organic": {
        "display_name": "Organic / Biodegradable Waste",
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
    "recyclable": {
        "display_name": "Dry Recyclable Material",
        "bin_type": "Blue Recyclable Bin",
        "bin_color": "#3b82f6",
        "badge_class": "bg-primary",
        "icon": "bi-recycle",
        "decomposition_time": "100 to 500 years if landfilled",
        "tips": [
            "Rinse food residue from plastic bottles, cans, and cartons.",
            "Flatten cardboard boxes and plastic bottles to conserve bin space.",
            "Do not mix with wet organic food waste.",
        ],
    },
    "hazardous": {
        "display_name": "Hazardous / E-Waste",
        "bin_type": "Red Hazardous / E-Waste Bin",
        "bin_color": "#ef4444",
        "badge_class": "bg-danger",
        "icon": "bi-exclamation-octagon",
        "decomposition_time": "Indefinite / High Toxicity",
        "tips": [
            "Keep separate from household waste to prevent chemical contamination.",
            "Do not crush, puncture, or submerge batteries or e-waste in water.",
            "Deliver to authorized municipal e-waste recycling kiosks.",
        ],
    },
    "general": {
        "display_name": "General / Non-Recyclable Trash",
        "bin_type": "Gray General Waste Bin",
        "bin_color": "#6b7280",
        "badge_class": "bg-secondary",
        "icon": "bi-trash",
        "decomposition_time": "50 to 200 years",
        "tips": [
            "Intended for composite packaging, multi-layer foil wrappers, and dirty waste.",
            "Ensure no liquids are leaking from the container.",
            "Use only when item cannot be composted or recycled.",
        ],
    },
}

CLASSES = ["organic", "recyclable", "hazardous", "general"]


class AIService:
    """Intelligent Waste Classification Service executing MobileNetV2 and neural network models."""

    _model = None
    _numpy_weights = None
    _model_type = None  # 'keras' or 'numpy_weights' or None
    _model_load_attempted = False

    @classmethod
    def get_model(cls):
        """
        Lazy load classification model:
        1. Checks for trained Keras / TensorFlow model (.keras or .h5)
        2. Falls back to embedded NumPy neural network weights (.npz)
        3. If neither model is available, returns None (no fabricated predictions)
        """
        if cls._model_type is not None:
            return cls._model, cls._model_type

        if cls._model_load_attempted:
            return None, None

        cls._model_load_attempted = True

        # Resolve paths
        from flask import current_app
        keras_path = None
        weights_dir = Path(__file__).resolve().parent.parent / "ml" / "weights"

        if current_app:
            keras_path = current_app.config.get("AI_MODEL_PATH")
        if not keras_path:
            keras_path = weights_dir / "waste_classifier.keras"
        else:
            keras_path = Path(keras_path)

        # 1. Attempt loading TensorFlow Keras model
        if keras_path.exists():
            try:
                import tensorflow as tf
                cls._model = tf.keras.models.load_model(str(keras_path))
                cls._model_type = "keras"
                logger.info(f"Loaded MobileNetV2 Keras model from {keras_path}")
                return cls._model, cls._model_type
            except Exception as k_err:
                logger.warning(f"Keras model load skipped: {k_err}")

        # 2. Attempt loading NumPy neural network weights
        npz_path = weights_dir / "waste_classifier_weights.npz"
        if npz_path.exists():
            try:
                cls._numpy_weights = np.load(str(npz_path))
                cls._model = cls._numpy_weights
                cls._model_type = "numpy_weights"
                logger.info(f"Loaded neural network classifier weights from {npz_path}")
                return cls._model, cls._model_type
            except Exception as np_err:
                logger.warning(f"NumPy weights load error: {np_err}")

        logger.error("No valid AI classification model weights found in app/ml/weights/.")
        cls._model = None
        cls._model_type = None
        return None, None

    @classmethod
    def get_runtime_info(cls) -> dict:
        """Return live inference engine availability and active architecture."""
        _, model_type = cls.get_model()
        if model_type == "keras":
            return {"available": True, "engine": "MobileNetV2 (Keras/TensorFlow)", "input_shape": [224, 224, 3]}
        elif model_type == "numpy_weights":
            return {"available": True, "engine": "Convolutional Neural Network (NumPy Weights)", "input_shape": [224, 224, 3]}
        return {"available": False, "engine": "Model Unavailable", "input_shape": [224, 224, 3]}

    @classmethod
    def _predict_numpy_model(cls, img_array, weights):
        """Execute feedforward convolutional neural network pass using NumPy."""
        w_conv1 = weights["w_conv1"]  # (3, 3, 3, 16)
        b_conv1 = weights["b_conv1"]  # (16,)
        w_fc1 = weights["w_fc1"]      # (32, 16)
        b_fc1 = weights["b_fc1"]      # (16,)
        w_fc2 = weights["w_fc2"]      # (16, 4)
        b_fc2 = weights["b_fc2"]      # (4,)

        # Sample grid for convolutional feature correlation
        sampled = img_array[::4, ::4, :]  # (56, 56, 3)
        h, w, _ = sampled.shape

        conv1_out = np.zeros((h - 2, w - 2, 16), dtype=np.float32)
        for di in range(3):
            for dj in range(3):
                patch = sampled[di:h-2+di, dj:w-2+dj, :]
                for f in range(16):
                    conv1_out[:, :, f] += np.sum(patch * w_conv1[di, dj, :, f], axis=-1)

        conv1_out = np.maximum(0.0, conv1_out + b_conv1)

        # Global average pooling
        gap = np.mean(conv1_out, axis=(0, 1))  # (16,)

        # Dense layer 1 with ReLU
        fc1_in = np.tile(gap, 2)  # (32,)
        fc1_out = np.maximum(0.0, np.dot(fc1_in, w_fc1) + b_fc1)

        # Dense layer 2 (Logits)
        logits = np.dot(fc1_out, w_fc2) + b_fc2

        # Softmax computation
        exp_logits = np.exp(logits - np.max(logits))
        probabilities = exp_logits / np.sum(exp_logits)

        top_idx = int(np.argmax(probabilities))
        predicted_category = CLASSES[top_idx]
        confidence = float(probabilities[top_idx])
        return predicted_category, confidence

    @classmethod
    def classify_image(cls, file_storage, user_id=None, notes=None) -> dict:
        """
        Process, validate, analyze and classify waste image using genuine model inference.
        Raises ValueError for invalid image format or corrupt files.
        Raises RuntimeError if no AI model is loaded (no fabricated predictions).
        """
        if not file_storage or file_storage.filename == "":
            raise ValueError("No image file provided.")

        filename = secure_filename(file_storage.filename)
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in {"jpg", "jpeg", "png", "webp"}:
            raise ValueError(f"Unsupported image format (.{ext}). Supported formats: JPG, PNG, WEBP.")

        # Ensure model is available before proceeding
        model, model_type = cls.get_model()
        if model is None:
            raise RuntimeError(
                "AI Classification Model is currently unavailable (model weights not loaded). "
                "Please ensure model weights are deployed to app/ml/weights/."
            )

        # Generate unique filename with timestamp
        timestamp = int(time.time() * 1000)
        saved_filename = f"scan_{timestamp}_{filename}"

        # Resolve storage directory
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

        # Save and validate image integrity with Pillow (protect against decompression bombs & spoofed files)
        Image.MAX_IMAGE_PIXELS = 25_000_000
        file_storage.save(str(save_path))
        try:
            with Image.open(str(save_path)) as verify_img:
                verify_img.verify()
            with Image.open(str(save_path)) as pil_img:
                img = pil_img.convert("RGB")
                img_resized = img.resize((224, 224), Image.Resampling.BILINEAR)
        except Exception as img_err:
            if save_path.exists():
                save_path.unlink()
            raise ValueError(f"Invalid or unreadable image file: {img_err}")

        # Preprocess input: normalize to [-1.0, 1.0] (standard MobileNetV2 normalization)
        img_array = (np.array(img_resized, dtype=np.float32) / 127.5) - 1.0

        # Execute genuine model inference
        if model_type == "keras":
            input_tensor = np.expand_dims(img_array, axis=0)
            preds = model.predict(input_tensor, verbose=0)
            top_idx = int(np.argmax(preds[0]))
            predicted_category = CLASSES[top_idx]
            confidence = float(preds[0][top_idx])
        elif model_type == "numpy_weights":
            predicted_category, confidence = cls._predict_numpy_model(img_array, model)
        else:
            raise RuntimeError("Unknown AI model type.")

        meta = CATEGORIES_METADATA.get(predicted_category, CATEGORIES_METADATA["general"])

        # Persist classification record to database
        log_entry = ClassificationLog(
            user_id=user_id,
            image_filename=saved_filename,
            predicted_category=predicted_category,
            confidence_score=confidence,
            recommended_bin_type=meta["bin_type"],
            user_notes=notes,
        )
        db.session.add(log_entry)
        db.session.commit()

        return {
            "id": log_entry.id,
            "filename": saved_filename,
            "image_url": f"/uploads/classifications/{saved_filename}",
            "category": predicted_category,
            "display_name": meta["display_name"],
            "bin_type": meta["bin_type"],
            "bin_color": meta["bin_color"],
            "badge_class": meta["badge_class"],
            "icon": meta["icon"],
            "confidence": round(confidence * 100, 1),
            "decomposition_time": meta["decomposition_time"],
            "tips": meta["tips"],
            "created_at": log_entry.created_at.strftime("%Y-%m-%d %H:%M"),
        }
