"""Data validation run by CT before training. Exits non-zero on any problem."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ml.data.make_dataset import MANIFEST, VARIANTS, load_manifest, sha256

MIN_PER_SPLIT = {"train": 10, "val": 3, "test": 3}


def validate_manifest(manifest: dict) -> list[str]:
    errors: list[str] = []
    images = manifest["images"]
    n_classes = len(manifest["classes"])
    ids = [e["id"] for e in images]
    if len(ids) != len(set(ids)):
        errors.append("duplicate image ids (leakage between splits)")
    for e in images:
        if e["split"] not in MIN_PER_SPLIT:
            errors.append(f"{e['id']}: bad split {e['split']}")
        if not e["labels"]:
            errors.append(f"{e['id']}: no labels")
        for c, x, y, w, h in e["labels"]:
            if not 0 <= int(c) < n_classes:
                errors.append(f"{e['id']}: class {c} out of range")
            if not all(0.0 <= v <= 1.0 for v in (x, y, w, h)):
                errors.append(f"{e['id']}: bbox not normalised")
        if e.get("variant", "normal") not in VARIANTS:
            errors.append(f"{e['id']}: unknown variant {e['variant']}")
        if len(e.get("sha256", "")) != 64:
            errors.append(f"{e['id']}: missing sha256")
    return errors


def validate_dataset(data_dir: Path, manifest: dict, tiny: bool) -> list[str]:
    errors: list[str] = []
    by_file = {e["file"]: e for e in manifest["images"]}
    for split, minimum in MIN_PER_SPLIT.items():
        files = sorted((data_dir / "images" / split).glob("*.jpg"))
        if len(files) < (1 if tiny else minimum):
            errors.append(f"split {split}: only {len(files)} images")
        for f in files:
            entry = by_file.get(f.name)
            if entry is None:
                errors.append(f"{f.name}: not in manifest")
            elif entry["split"] != split:
                errors.append(f"{f.name}: in {split} but manifest says {entry['split']}")
            elif entry.get("variant", "normal") == "normal" and sha256(f) != entry["sha256"]:
                # derived variants are rebuilt from the original, whose hash fetch() verified
                errors.append(f"{f.name}: hash mismatch")
            if not (data_dir / "labels" / split / f.name.replace(".jpg", ".txt")).is_file():
                errors.append(f"{f.name}: missing label file")
    if not (data_dir / "data.yaml").is_file():
        errors.append("data.yaml missing")
    return errors


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--data", required=True)
    p.add_argument("--manifest", default=str(MANIFEST))
    p.add_argument("--tiny", action="store_true")
    args = p.parse_args(argv)
    manifest = load_manifest(Path(args.manifest))
    errors = validate_manifest(manifest) + validate_dataset(Path(args.data), manifest, args.tiny)
    if errors:
        print("DATA VALIDATION FAILED:\n  " + "\n  ".join(errors[:50]))
        sys.exit(1)
    print(f"data validation OK ({len(manifest['images'])} images in manifest)")


if __name__ == "__main__":
    main()
