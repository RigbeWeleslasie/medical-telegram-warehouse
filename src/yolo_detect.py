import csv
import logging
import os
from pathlib import Path

from ultralytics import YOLO

IMAGES_ROOT = Path("data/raw/images")
OUTPUT_CSV = Path("data/yolo_detections.csv")
LOG_DIR = Path("logs")
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_DIR / "yolo_detect.log"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger("yolo_detect")

# COCO class names that map to product containers and persons
PERSON_CLASSES = {"person"}
PRODUCT_CLASSES = {"bottle", "cup", "bowl", "vase", "book", "cell phone", "scissors",
                   "toothbrush", "hair drier", "handbag", "backpack", "suitcase"}


def classify_image(detected_classes: set[str]) -> str:
    has_person = bool(detected_classes & PERSON_CLASSES)
    has_product = bool(detected_classes & PRODUCT_CLASSES)
    if has_person and has_product:
        return "promotional"
    elif has_product and not has_person:
        return "product_display"
    elif has_person and not has_product:
        return "lifestyle"
    else:
        return "other"


def run_detection() -> None:
    model = YOLO("yolov8n.pt")
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)

    rows = []
    image_paths = sorted(IMAGES_ROOT.rglob("*.jpg"))
    logger.info(f"Running YOLO detection on {len(image_paths)} images")

    for image_path in image_paths:
        parts = image_path.parts
        channel_name = parts[3] if len(parts) > 3 else "unknown"
        message_id = image_path.stem

        try:
            results = model(str(image_path), verbose=False)[0]
        except Exception as exc:
            logger.error(f"Detection failed for {image_path}: {exc}")
            continue

        detected_classes = set()
        if results.boxes is not None and len(results.boxes) > 0:
            for box in results.boxes:
                cls_id = int(box.cls[0])
                cls_name = model.names[cls_id]
                confidence = float(box.conf[0])
                detected_classes.add(cls_name)
                rows.append({
                    "message_id": message_id,
                    "channel_name": channel_name,
                    "detected_class": cls_name,
                    "confidence_score": round(confidence, 4),
                    "image_category": None,  # filled below
                })
        else:
            rows.append({
                "message_id": message_id,
                "channel_name": channel_name,
                "detected_class": None,
                "confidence_score": None,
                "image_category": None,
            })

        category = classify_image(detected_classes)
        for row in rows:
            if row["message_id"] == message_id and row["channel_name"] == channel_name:
                row["image_category"] = category

    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["message_id", "channel_name",
                                               "detected_class", "confidence_score",
                                               "image_category"])
        writer.writeheader()
        writer.writerows(rows)

    logger.info(f"Detection complete: {len(rows)} detection rows written to {OUTPUT_CSV}")


if __name__ == "__main__":
    run_detection()
