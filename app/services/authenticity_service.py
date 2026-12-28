import hashlib
import io
from pathlib import Path
from typing import Optional
import numpy as np
from PIL import Image, ImageChops, ImageOps

from app.models import ClassificationLog, PickupRequest


AI_EDITING_TAGS = (
    "photoshop",
    "canva",
    "midjourney",
    "dall-e",
    "dalle",
    "stable diffusion",
    "automatic1111",
    "comfyui",
    "firefly",
    "gemini",
    "gimp",
    "imagen",
    "ai generated",
    "synthetic",
)


def compute_sha256(image_path: Path) -> str:
    """Compute SHA-256 hex digest of an image file."""
    h = hashlib.sha256()
    with open(image_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_dhash(img: Image.Image, hash_size: int = 8) -> str:
    """Compute 64-bit perceptual difference hash (dHash) as a 16-char hex string."""
    gray = ImageOps.grayscale(img).resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.int16)
    diff = arr[:, 1:] > arr[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    return f"{int(bits, 2):0{hash_size * hash_size // 4}x}"


def _hamming_distance_hex(h1: str, h2: str) -> int:
    """Compute Hamming distance between two hex perceptual hashes."""
    if not h1 or not h2 or len(h1) != len(h2):
        return 999
    return (int(h1, 16) ^ int(h2, 16)).bit_count()


def _analyze_ela_and_fft(img: Image.Image) -> dict:
    """Compute real Error Level Analysis (ELA) variance and 2D FFT high-frequency ratio."""
    rgb = img.convert("RGB")
    buf = io.BytesIO()
    rgb.save(buf, format="JPEG", quality=90)
    buf.seek(0)
    recompressed = Image.open(buf).convert("RGB")

    ela_diff = ImageChops.difference(rgb, recompressed)
    ela_arr = np.asarray(ela_diff, dtype=np.float32)
    ela_std = float(np.std(ela_arr))
    ela_mean = float(np.mean(ela_arr))

    # 2D FFT spectrum analysis on 256x256 grayscale
    gray = np.asarray(ImageOps.grayscale(rgb).resize((256, 256), Image.Resampling.BILINEAR), dtype=np.float32)
    f = np.fft.fftshift(np.fft.fft2(gray))
    mag = np.log1p(np.abs(f))
    cy, cx = 128, 128
    yy, xx = np.ogrid[:256, :256]
    dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    total_energy = float(np.sum(mag)) + 1e-6
    hf_energy = float(np.sum(mag[dist >= 64.0]))
    hf_ratio = hf_energy / total_energy

    return {
        "ela_std": round(ela_std, 3),
        "ela_mean": round(ela_mean, 3),
        "hf_ratio": round(hf_ratio, 4),
    }


def verify_image_authenticity(
    image_path: str | Path,
    capture_source: str = "upload",
    capture_lat: Optional[float] = None,
    capture_lng: Optional[float] = None,
) -> dict:
    """
    Run multi-layer forensic verification before accepting any waste or pickup proof image:
      1. EXIF metadata forensics (Make/Model/DateTimeOriginal & editing/AI software tags)
      2. SHA-256 & perceptual dHash duplicate detection against PostgreSQL history
      3. Error Level Analysis (ELA) variance + 2D FFT high-frequency spectrum analysis
      4. Live camera capture priority bonus when captured via live device camera with GPS
    """
    path = Path(image_path)
    reasons = []
    score = 82.0  # Base score before forensic deductions/bonuses
    ai_tag_detected = False
    is_duplicate = False

    sha256 = compute_sha256(path)

    with Image.open(path) as img:
        phash = compute_dhash(img)

        # 1. EXIF & PNG metadata forensics
        exif = img.getexif()
        has_make = bool(exif.get(271)) if exif else False
        has_model = bool(exif.get(272)) if exif else False
        has_dt = bool(exif.get(36867) or exif.get(306)) if exif else False

        metadata_blobs = []
        if exif:
            for tag_id in (271, 272, 305, 270, 315, 33432):
                val = exif.get(tag_id)
                if val:
                    metadata_blobs.append(str(val))
        for k, v in (img.info or {}).items():
            if isinstance(v, (str, bytes)):
                metadata_blobs.append(f"{k}:{v}")

        joined_meta = " ".join(metadata_blobs).lower()
        matched_tags = [tag for tag in AI_EDITING_TAGS if tag in joined_meta]
        if matched_tags:
            ai_tag_detected = True
            score -= 48.0
            reasons.append(f"Editing/AI software tag detected in metadata ({', '.join(matched_tags)})")

        if not (has_make or has_model or has_dt):
            score -= 24.0
            reasons.append("Missing camera EXIF metadata (Make/Model/DateTimeOriginal)")
        else:
            score += 10.0

        # 2. Synthetic artifact analysis (ELA + FFT)
        stats = _analyze_ela_and_fft(img)
        if stats["ela_std"] < 1.2:
            score -= 18.0
            reasons.append(f"Unusually uniform ELA compression variance (std={stats['ela_std']})")
        elif stats["ela_std"] > 28.0:
            score -= 14.0
            reasons.append(f"High ELA edge discontinuity suggesting re-editing (std={stats['ela_std']})")

        if stats["hf_ratio"] < 0.14:
            score -= 16.0
            reasons.append(f"Low high-frequency FFT spectrum ({stats['hf_ratio']}), typical of synthetic/upscaled images")

        # 2b. OpenCV Resolution & Laplacian Blur Variance Check
        w, h = img.size
        stats["resolution"] = f"{w}x{h}"
        if w < 128 or h < 128:
            score -= 15.0
            reasons.append(f"Low image resolution ({w}x{h}; minimum 128x128 recommended)")
        try:
            import cv2
            gray_cv = cv2.cvtColor(np.asarray(img.convert("RGB")), cv2.COLOR_RGB2GRAY)
            lap_var = float(cv2.Laplacian(gray_cv, cv2.CV_64F).var())
            stats["laplacian_var"] = round(lap_var, 2)
            if lap_var < 12.0:
                score -= 12.0
                reasons.append(f"Blurry or flat image detected (OpenCV Laplacian variance={lap_var:.1f})")
        except Exception:
            stats["laplacian_var"] = None

    # 3. Duplicate / Stock Photo detection in PostgreSQL
    try:
        exact_dup = (
            ClassificationLog.query.filter_by(image_sha256=sha256).first()
            or PickupRequest.query.filter_by(proof_sha256=sha256).first()
        )
        if exact_dup:
            is_duplicate = True
            score -= 45.0
            reasons.append("Exact duplicate image (SHA-256) already recorded in system")
        else:
            recent_phashes = [
                r[0] for r in ClassificationLog.query.with_entities(ClassificationLog.image_phash)
                .filter(ClassificationLog.image_phash.isnot(None))
                .order_by(ClassificationLog.id.desc())
                .limit(200)
                .all()
            ] + [
                r[0] for r in PickupRequest.query.with_entities(PickupRequest.proof_phash)
                .filter(PickupRequest.proof_phash.isnot(None))
                .order_by(PickupRequest.id.desc())
                .limit(200)
                .all()
            ]
            for existing_ph in recent_phashes:
                if _hamming_distance_hex(phash, existing_ph) <= 4:
                    is_duplicate = True
                    score -= 35.0
                    reasons.append("Near-duplicate perceptual hash (dHash) matched an existing upload")
                    break
    except Exception:
        # Safe fallback if invoked outside DB context
        pass

    # 4. Live Camera Capture Priority
    if capture_source == "camera" and not ai_tag_detected and not is_duplicate:
        score += 12.0
        if capture_lat is not None and capture_lng is not None:
            score += 4.0

    score = round(max(0.0, min(100.0, score)), 1)

    if ai_tag_detected or (score < 45.0 and stats["hf_ratio"] < 0.14):
        label = "LIKELY_AI_GENERATED"
    elif is_duplicate or score < 65.0:
        label = "SUSPICIOUS_DOWNLOADED"
    else:
        label = "LIKELY_REAL_CAMERA"

    needs_admin_review = label != "LIKELY_REAL_CAMERA" or is_duplicate
    if not reasons:
        reasons.append("Camera/sensor characteristics within normal range")

    return {
        "authenticity_score": score,
        "authenticity_label": label,
        "authenticity_reasons": reasons,
        "reasons_text": "; ".join(reasons),
        "needs_admin_review": needs_admin_review,
        "is_duplicate": is_duplicate,
        "sha256": sha256,
        "phash": phash,
        "forensics": stats,
    }
