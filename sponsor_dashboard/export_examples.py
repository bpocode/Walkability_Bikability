"""Refresh the dashboard snapshot after running Model_Testing.ipynb."""
import csv
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

DEST = Path(__file__).resolve().parent / "model_examples"
ROOT = DEST.parent.parent
RESULTS = ROOT / "Model Results/full_sample"
COLORS = {"road": "steelblue", "sidewalk": "orange", "bike lane": "cyan"}


def rows(path):
    with path.open(encoding="utf-8") as file:
        return list(csv.DictReader(file))


def export():
    DEST.mkdir(exist_ok=True)
    manifest = rows(ROOT / "Annotation Sample/sample_manifest.csv")
    examples = {r["sample_id"]: r for r in manifest if r["sample_id"] in ("A024", "A200")}
    boxes = rows(RESULTS / "grounding_dino/predictions.csv")
    for sid, example in examples.items():
        # Use the original already shipped with the route map.
        photo = Image.open(ROOT / example["source_image"]).convert("RGB")
        for model in ("segformer_b2", "mask2former"):
            folder = RESULTS / model
            mask = np.load(folder / "masks" / f"{sid}.npy")
            overlay = photo.copy()
            for row in rows(folder / "predictions.csv"):
                label = row["class_label"].lower()
                if row["sample_id"] == sid and label in COLORS:
                    region = Image.fromarray(mask == int(row["class_id"]))
                    overlay.paste(COLORS[label], (0, 0, *photo.size), region)
            Image.blend(photo, overlay, 0.55).save(DEST / f"{sid}_{model}.jpg", quality=92)
        shutil.copyfile(RESULTS / f"grounding_dino/previews/{sid}.jpg", DEST / f"{sid}_boxes.jpg")
        example["labels"] = [b["class_label"] for b in boxes if b["sample_id"] == sid]
    snapshot = {
        "examples": examples,
        "boxes": len(boxes),
        "images_with_boxes": len({b["sample_id"] for b in boxes}),
        "confidence": sum(float(b["confidence"]) for b in boxes) / len(boxes),
    }
    (DEST / "summary.json").write_text(json.dumps(snapshot, indent=2) + "\n")
    for name in ("performance.csv", "coverage_percent.csv", "detections.csv"):
        shutil.copyfile(RESULTS / "comparison" / name, DEST / name)


if __name__ == "__main__":
    export()
