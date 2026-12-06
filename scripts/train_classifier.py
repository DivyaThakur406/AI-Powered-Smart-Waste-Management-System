"""
ECO-SMART Real MobileNetV2 Transfer Learning Training, Evaluation & ONNX Export Pipeline.
Trains on stratified MIT-licensed waste datasets:
  Classes: cardboard, glass, hazardous, metal, organic, paper, plastic, trash
Outputs:
  - app/ml/weights/waste_classifier.onnx (Production ONNX model)
  - app/ml/weights/model_metrics.json (Verified test-set evaluation metrics & config)
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch
import torch.nn as nn
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.utils.class_weight import compute_class_weight
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data" / "datasets" / "processed"
WEIGHTS_DIR = BASE_DIR / "app" / "ml" / "weights"
ONNX_PATH = WEIGHTS_DIR / "waste_classifier.onnx"
PT_PATH = WEIGHTS_DIR / "waste_classifier_best.pt"
METRICS_PATH = WEIGHTS_DIR / "model_metrics.json"

IMAGENET_MEAN = [0.485, 0.456, 0.406]
IMAGENET_STD = [0.229, 0.224, 0.225]


def set_seed(seed: int = 42):
    torch.manual_seed(seed)
    np.random.seed(seed)


def get_dataloaders(batch_size: int = 32):
    train_tfms = transforms.Compose([
        transforms.RandomResizedCrop(224, scale=(0.8, 1.0)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=15),
        transforms.ColorJitter(brightness=0.2, contrast=0.2, saturation=0.2),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])
    eval_tfms = transforms.Compose([
        transforms.Resize(256),
        transforms.CenterCrop(224),
        transforms.ToTensor(),
        transforms.Normalize(mean=IMAGENET_MEAN, std=IMAGENET_STD),
    ])

    train_ds = datasets.ImageFolder(DATA_DIR / "train", transform=train_tfms)
    val_ds = datasets.ImageFolder(DATA_DIR / "val", transform=eval_tfms)
    test_ds = datasets.ImageFolder(DATA_DIR / "test", transform=eval_tfms)

    assert train_ds.classes == val_ds.classes == test_ds.classes, "Class mismatch across splits!"

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=batch_size, shuffle=False, num_workers=0)

    return train_ds, val_ds, test_ds, train_loader, val_loader, test_loader


def build_mobilenetv2(num_classes: int) -> nn.Module:
    weights = models.MobileNet_V2_Weights.DEFAULT
    model = models.mobilenet_v2(weights=weights)
    in_features = model.classifier[1].in_features
    model.classifier = nn.Sequential(
        nn.Dropout(p=0.3),
        nn.Linear(in_features, 256),
        nn.ReLU(inplace=True),
        nn.Dropout(p=0.2),
        nn.Linear(256, num_classes),
    )
    return model


def run_epoch(model, loader, criterion, optimizer=None, device="cpu"):
    is_train = optimizer is not None
    model.train() if is_train else model.eval()

    total_loss = 0.0
    correct = 0
    total = 0

    with torch.set_grad_enabled(is_train):
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            if is_train:
                optimizer.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            if is_train:
                loss.backward()
                optimizer.step()

            total_loss += loss.item() * images.size(0)
            preds = outputs.argmax(dim=1)
            correct += (preds == labels).sum().item()
            total += images.size(0)

    return total_loss / max(1, total), correct / max(1, total)


def evaluate_on_test(model, test_loader, class_names, device="cpu"):
    model.eval()
    all_preds = []
    all_labels = []

    with torch.no_grad():
        for images, labels in test_loader:
            images = images.to(device)
            outputs = model(images)
            preds = outputs.argmax(dim=1).cpu().numpy()
            all_preds.extend(preds.tolist())
            all_labels.extend(labels.numpy().tolist())

    acc = accuracy_score(all_labels, all_preds)
    prec_macro, rec_macro, f1_macro, _ = precision_recall_fscore_support(
        all_labels, all_preds, average="macro", zero_division=0
    )
    _, _, f1_weighted, _ = precision_recall_fscore_support(
        all_labels, all_preds, average="weighted", zero_division=0
    )
    report_dict = classification_report(
        all_labels, all_preds, target_names=class_names, output_dict=True, zero_division=0
    )
    cm = confusion_matrix(all_labels, all_preds).tolist()

    return {
        "accuracy": round(float(acc), 4),
        "macro_precision": round(float(prec_macro), 4),
        "macro_recall": round(float(rec_macro), 4),
        "macro_f1": round(float(f1_macro), 4),
        "weighted_f1": round(float(f1_weighted), 4),
        "per_class": {
            cls: {
                "precision": round(float(report_dict[cls]["precision"]), 4),
                "recall": round(float(report_dict[cls]["recall"]), 4),
                "f1_score": round(float(report_dict[cls]["f1-score"]), 4),
                "support": int(report_dict[cls]["support"]),
            }
            for cls in class_names
        },
        "confusion_matrix": cm,
        "test_samples": len(all_labels),
    }


def export_to_onnx(model, num_classes: int):
    model.eval()
    dummy_input = torch.randn(1, 3, 224, 224)
    WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)

    # Export using legacy exporter (dynamo=False) so all weights remain embedded in a single .onnx file
    torch.onnx.export(
        model,
        dummy_input,
        str(ONNX_PATH),
        export_params=True,
        opset_version=17,
        do_constant_folding=True,
        input_names=["input"],
        output_names=["logits"],
        dynamic_axes={"input": {0: "batch_size"}, "logits": {0: "batch_size"}},
        dynamo=False,
    )

    onnx_model = onnx.load(str(ONNX_PATH))
    onnx.checker.check_model(onnx_model)

    # Verify ONNX Runtime parity against PyTorch
    sess = ort.InferenceSession(str(ONNX_PATH), providers=["CPUExecutionProvider"])
    test_np = np.random.randn(1, 3, 224, 224).astype(np.float32)
    with torch.no_grad():
        pt_out = model(torch.from_numpy(test_np)).numpy()
    ort_out = sess.run(None, {"input": test_np})[0]
    max_diff = float(np.max(np.abs(pt_out - ort_out)))
    print(f"[+] ONNX export verified ({ONNX_PATH.stat().st_size / (1024*1024):.2f} MB) | Max PyTorch/ONNX diff: {max_diff:.6f}")
    assert max_diff < 1e-4, f"ONNX parity check failed: max_diff={max_diff}"
    assert ort_out.shape == (1, num_classes)


def train_and_evaluate(warmup_epochs: int = 3, finetune_epochs: int = 4, batch_size: int = 32):
    set_seed(42)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"\n==================================================================")
    print(f" [ECO-SMART] MobileNetV2 Transfer Learning Pipeline (Device: {device})")
    print(f"==================================================================")

    train_ds, val_ds, test_ds, train_loader, val_loader, test_loader = get_dataloaders(batch_size)
    class_names = train_ds.classes
    num_classes = len(class_names)
    print(f" Classes ({num_classes}): {class_names}")
    print(f" Train: {len(train_ds)} | Val: {len(val_ds)} | Test: {len(test_ds)}")

    # Compute balanced class weights to handle class imbalance
    y_train_indices = np.array(train_ds.targets)
    weights_np = compute_class_weight(
        class_weight="balanced", classes=np.arange(num_classes), y=y_train_indices
    )
    class_weights = torch.tensor(weights_np, dtype=torch.float32).to(device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)

    model = build_mobilenetv2(num_classes).to(device)

    best_val_acc = 0.0
    history = []

    # Phase A: Train classification head with frozen MobileNetV2 backbone
    print("\n--- Phase A: Training Classification Head (Backbone Frozen) ---")
    for param in model.features.parameters():
        param.requires_grad = False

    optimizer_a = torch.optim.AdamW(model.classifier.parameters(), lr=1e-3, weight_decay=1e-4)
    for epoch in range(1, warmup_epochs + 1):
        t0 = time.time()
        tr_loss, tr_acc = run_epoch(model, train_loader, criterion, optimizer_a, device)
        val_loss, val_acc = run_epoch(model, val_loader, criterion, None, device)
        dt = time.time() - t0
        print(f"  [Head Epoch {epoch}/{warmup_epochs}] train_loss={tr_loss:.4f} train_acc={tr_acc:.4f} | val_loss={val_loss:.4f} val_acc={val_acc:.4f} ({dt:.1f}s)")
        history.append({"phase": "head", "epoch": epoch, "train_acc": round(tr_acc, 4), "val_acc": round(val_acc, 4)})
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
            torch.save(model.state_dict(), PT_PATH)

    # Phase B: Fine-tune top MobileNetV2 inverted residual blocks (features[14:])
    print("\n--- Phase B: Fine-Tuning Top MobileNetV2 Blocks (features[14:]) ---")
    for idx, block in enumerate(model.features):
        if idx >= 14:
            for param in block.parameters():
                param.requires_grad = True

    trainable_params = [p for p in model.parameters() if p.requires_grad]
    optimizer_b = torch.optim.AdamW(trainable_params, lr=2e-4, weight_decay=1e-4)
    scheduler_b = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer_b, T_max=finetune_epochs)

    for epoch in range(1, finetune_epochs + 1):
        t0 = time.time()
        tr_loss, tr_acc = run_epoch(model, train_loader, criterion, optimizer_b, device)
        val_loss, val_acc = run_epoch(model, val_loader, criterion, None, device)
        scheduler_b.step()
        dt = time.time() - t0
        print(f"  [FineTune Epoch {epoch}/{finetune_epochs}] train_loss={tr_loss:.4f} train_acc={tr_acc:.4f} | val_loss={val_loss:.4f} val_acc={val_acc:.4f} ({dt:.1f}s)")
        history.append({"phase": "finetune", "epoch": epoch, "train_acc": round(tr_acc, 4), "val_acc": round(val_acc, 4)})
        if val_acc > best_val_acc:
            best_val_acc = val_acc
            torch.save(model.state_dict(), PT_PATH)

    # Load best checkpoint for final held-out Test Evaluation & ONNX Export
    model.load_state_dict(torch.load(PT_PATH, map_location=device))
    print(f"\n[+] Best Validation Accuracy: {best_val_acc * 100:.2f}%")
    print("[+] Evaluating best checkpoint on held-out Test split...")
    test_metrics = evaluate_on_test(model, test_loader, class_names, device)

    print(f"\n=== HELD-OUT TEST EVALUATION ({test_metrics['test_samples']} images) ===")
    print(f"  Accuracy        : {test_metrics['accuracy'] * 100:.2f}%")
    print(f"  Macro Precision : {test_metrics['macro_precision'] * 100:.2f}%")
    print(f"  Macro Recall    : {test_metrics['macro_recall'] * 100:.2f}%")
    print(f"  Macro F1-Score  : {test_metrics['macro_f1'] * 100:.2f}%")
    print(f"  Weighted F1     : {test_metrics['weighted_f1'] * 100:.2f}%")

    # Export to ONNX for fast lightweight production inference
    export_to_onnx(model.cpu(), num_classes)

    # Save metrics & metadata
    metadata = {
        "model_architecture": "MobileNetV2 (ImageNet Pretrained + Fine-Tuned)",
        "framework": "PyTorch -> ONNX Runtime",
        "classes": class_names,
        "input_shape": [1, 3, 224, 224],
        "normalization": {"mean": IMAGENET_MEAN, "std": IMAGENET_STD},
        "datasets": [
            {"name": "TrashNet (garythung/trashnet)", "license": "MIT"},
            {"name": "Waste Garbage Management Dataset (kdkd1/waste-garbage-management-dataset)", "license": "MIT"},
        ],
        "training_config": {
            "seed": 42,
            "batch_size": batch_size,
            "warmup_epochs": warmup_epochs,
            "finetune_epochs": finetune_epochs,
            "class_weighting": "balanced",
            "train_samples": len(train_ds),
            "val_samples": len(val_ds),
            "test_samples": len(test_ds),
        },
        "best_val_accuracy": round(float(best_val_acc), 4),
        "test_metrics": test_metrics,
        "history": history,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    METRICS_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(f"[+] Saved evaluation metrics to {METRICS_PATH}")


if __name__ == "__main__":
    train_and_evaluate()
