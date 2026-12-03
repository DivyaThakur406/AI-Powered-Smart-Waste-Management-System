"""
ECO-SMART MobileNetV2 Transfer Learning Training Pipeline.
Trains a waste classification model on 4 categories:
  0: Organic
  1: Recyclable
  2: Hazardous / E-Waste
  3: General Waste
Saves output to app/ml/weights/waste_classifier.keras
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def build_mobilenet_model(num_classes: int = 4):
    """Construct MobileNetV2 architecture with transfer learning classification head."""
    try:
        import tensorflow as tf
        from tensorflow.keras.applications import MobileNetV2
        from tensorflow.keras import layers, models
    except ImportError:
        print("[ERROR] TensorFlow is required to execute this training script.")
        print("        Install TensorFlow via: pip install tensorflow")
        sys.exit(1)

    base_model = MobileNetV2(
        weights="imagenet",
        include_top=False,
        input_shape=(224, 224, 3)
    )
    base_model.trainable = False  # Freeze base feature extractor

    inputs = tf.keras.Input(shape=(224, 224, 3))
    x = tf.keras.applications.mobilenet_v2.preprocess_input(inputs)
    x = base_model(x, training=False)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dropout(0.25)(x)
    x = layers.Dense(128, activation="relu")(x)
    x = layers.BatchNormalization()(x)
    outputs = layers.Dense(num_classes, activation="softmax")(x)

    model = models.Model(inputs=inputs, outputs=outputs, name="ecosmart_waste_mobilenetv2")
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=1e-3),
        loss="categorical_crossentropy",
        metrics=["accuracy"]
    )
    return model


def train_classifier(dataset_dir: str = None, epochs: int = 15, batch_size: int = 32):
    """Train MobileNetV2 on waste dataset directory and export weights."""
    try:
        import tensorflow as tf
    except ImportError:
        print("[ERROR] TensorFlow is required for model training.")
        return

    output_path = BASE_DIR / "app" / "ml" / "weights" / "waste_classifier.keras"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    model = build_mobilenet_model(num_classes=4)
    model.summary()

    if dataset_dir and Path(dataset_dir).exists():
        print(f"\n[+] Loading waste training dataset from: {dataset_dir}")
        train_ds = tf.keras.utils.image_dataset_from_directory(
            dataset_dir,
            validation_split=0.2,
            subset="training",
            seed=42,
            image_size=(224, 224),
            batch_size=batch_size,
            label_mode="categorical",
        )
        val_ds = tf.keras.utils.image_dataset_from_directory(
            dataset_dir,
            validation_split=0.2,
            subset="validation",
            seed=42,
            image_size=(224, 224),
            batch_size=batch_size,
            label_mode="categorical",
        )
        print("\n[+] Initiating transfer learning fine-tuning...")
        model.fit(train_ds, validation_data=val_ds, epochs=epochs)
    else:
        print("\n[i] No dataset directory specified. Model architecture built successfully.")
        print(f"    To train on custom waste dataset:")
        print(f"    python scripts/train_classifier.py --dataset path/to/dataset --epochs 20")

    model.save(str(output_path))
    print(f"\n[SUCCESS] MobileNetV2 waste classifier saved to: {output_path}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Train MobileNetV2 Waste Classifier for ECO-SMART.")
    parser.add_argument("--dataset", help="Path to waste dataset folder containing class subdirectories")
    parser.add_argument("--epochs", type=int, default=15, help="Number of training epochs")
    parser.add_argument("--batch-size", type=int, default=32, help="Batch size")
    args = parser.parse_args()

    train_classifier(dataset_dir=args.dataset, epochs=args.epochs, batch_size=args.batch_size)
