"""Reproducible vehicle dataset built from COCO val2017.

Sub-commands
------------
build-manifest  (run once, needs the COCO annotation zip) selects images with a fixed seed,
                downloads them to compute hashes and writes ``data/manifest.json`` (dataset)
                plus ``data/pool.json`` (reserved batches used to simulate "new data").
fetch           rebuilds the YOLO-format dataset from the committed manifest. Needs only
                public internet (images.cocodataset.org), no AWS credentials.
add-batch       moves the next reserved batch from the pool into the dataset ("new data arrives").
                ``--split test`` adds it to the evaluation set; ``--variant night`` stores it as a
                low-light batch (data drift demo): darkened + sensor noise, rebuilt deterministically
                from the original, hash-verified COCO image by ``fetch``.

COCO is licensed CC BY 4.0 (annotations) and images are under their Flickr licences;
see README "Dataset" section.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import sys
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "data" / "manifest.json"
POOL = ROOT / "data" / "pool.json"
IMAGE_CACHE = ROOT / ".cache" / "coco_val2017"
IMAGE_URL = "http://images.cocodataset.org/val2017/{file}"

CLASSES = ["bicycle", "car", "motorcycle", "bus", "truck"]
COCO_IDS = {2: 0, 3: 1, 4: 2, 6: 3, 8: 4}  # COCO category id -> our class index
SPLITS = {"train": 0.70, "val": 0.15, "test": 0.15}
VARIANTS = ("normal", "night")
NIGHT_BRIGHTNESS = 0.12  # measured: drops the COCO-pretrained yolo11n below the CT gate (docs/DECISIONS.md)
NIGHT_NOISE_SIGMA = 10.0


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(file: str, expected_sha: str | None = None, retries: int = 4) -> Path:
    IMAGE_CACHE.mkdir(parents=True, exist_ok=True)
    target = IMAGE_CACHE / file
    if target.is_file() and (expected_sha is None or sha256(target) == expected_sha):
        return target
    url = IMAGE_URL.format(file=file)
    for attempt in range(1, retries + 1):
        try:
            tmp = target.with_suffix(".part")
            with urllib.request.urlopen(url, timeout=60) as resp, tmp.open("wb") as out:  # noqa: S310 (fixed https/http COCO host)
                shutil.copyfileobj(resp, out)
            tmp.replace(target)
            break
        except OSError as exc:
            if attempt == retries:
                raise RuntimeError(f"download failed for {url}: {exc}") from exc
            time.sleep(2 * attempt)
    if expected_sha and sha256(target) != expected_sha:
        raise RuntimeError(f"hash mismatch for {file}")
    return target


def _load_annotations(zip_path: Path) -> dict:
    with zipfile.ZipFile(zip_path) as zf, zf.open("annotations/instances_val2017.json") as fh:
        return json.load(fh)


def _yolo_labels(anns: list[dict], width: int, height: int) -> list[list[float]]:
    labels = []
    for a in anns:
        if a.get("iscrowd") or a["category_id"] not in COCO_IDS:
            continue
        x, y, w, h = a["bbox"]
        if w < 1 or h < 1:
            continue
        labels.append(
            [
                COCO_IDS[a["category_id"]],
                round((x + w / 2) / width, 6),
                round((y + h / 2) / height, 6),
                round(w / width, 6),
                round(h / height, 6),
            ]
        )
    return labels


def build_manifest(args: argparse.Namespace) -> None:
    coco = _load_annotations(Path(args.annotations))
    images = {img["id"]: img for img in coco["images"]}
    anns_by_image: dict[int, list[dict]] = {}
    for a in coco["annotations"]:
        anns_by_image.setdefault(a["image_id"], []).append(a)

    candidates = []
    for image_id in sorted(anns_by_image):
        img = images[image_id]
        labels = _yolo_labels(anns_by_image[image_id], img["width"], img["height"])
        if labels:
            candidates.append((img, labels))
    print(f"{len(candidates)} val2017 images contain at least one vehicle class")

    rng = random.Random(args.seed)  # noqa: S311 (reproducible sampling, not crypto)
    rng.shuffle(candidates)
    pool_size = args.pool_batches * args.batch_size
    chosen, reserved = candidates[: args.n], candidates[args.n : args.n + pool_size]

    def entry(img: dict, labels: list, split: str, batch: str) -> dict:
        return {
            "id": img["id"],
            "file": img["file_name"],
            "width": img["width"],
            "height": img["height"],
            "split": split,
            "batch": batch,
            "labels": labels,
        }

    n_train = int(len(chosen) * SPLITS["train"])
    n_val = int(len(chosen) * SPLITS["val"])
    entries = []
    for i, (img, labels) in enumerate(chosen):
        split = "train" if i < n_train else "val" if i < n_train + n_val else "test"
        entries.append(entry(img, labels, split, "base"))
    pool = []
    for b in range(args.pool_batches):
        part = reserved[b * args.batch_size : (b + 1) * args.batch_size]
        pool.append(
            {
                "batch": f"batch-{b + 1:02d}",
                "images": [entry(i, lab, "train", f"batch-{b + 1:02d}") for i, lab in part],
            }
        )

    everything = entries + [e for p in pool for e in p["images"]]
    print(f"downloading {len(everything)} images to hash them ...")
    with ThreadPoolExecutor(max_workers=16) as ex:
        paths = list(ex.map(lambda e: download(e["file"]), everything))
    for e, p in zip(everything, paths, strict=True):
        e["sha256"] = sha256(p)

    header = {
        "version": 1,
        "source": "COCO 2017 val (https://cocodataset.org)",
        "license": "Annotations CC BY 4.0; images per Flickr terms (see README)",
        "classes": CLASSES,
        "seed": args.seed,
    }
    _write_json(MANIFEST, {**header, "images": sorted(entries, key=lambda e: (e["split"], e["id"]))})
    _write_json(POOL, {**header, "batches": pool})
    counts = {s: sum(e["split"] == s for e in entries) for s in SPLITS}
    print(f"manifest: {counts}; pool: {len(pool)} batches x {args.batch_size}")


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=False) + "\n", encoding="utf-8")


def load_manifest(path: Path = MANIFEST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def tiny_subset(images: list[dict], n: int) -> list[dict]:
    """Deterministic small subset for CI: ~60% train, 20% val, 20% test."""
    quota = {"train": max(1, int(n * 0.6)), "val": max(1, int(n * 0.2))}
    quota["test"] = max(1, n - quota["train"] - quota["val"])
    out = []
    for split, k in quota.items():
        out += [e for e in images if e["split"] == split][:k]
    return out


def apply_variant(src: Path, dst: Path, variant: str, seed: int) -> None:
    """Write ``src`` to ``dst`` as ``variant``. Deterministic for a given seed (the image id)."""
    if variant == "normal":
        shutil.copyfile(src, dst)
        return
    if variant != "night":
        raise ValueError(f"unknown variant {variant!r}")
    import numpy as np
    from PIL import Image, ImageEnhance

    with Image.open(src) as im:
        img = ImageEnhance.Brightness(im.convert("RGB")).enhance(NIGHT_BRIGHTNESS)
    arr = np.asarray(img, dtype=np.float32)
    arr += np.random.default_rng(seed).normal(0.0, NIGHT_NOISE_SIGMA, arr.shape)
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(dst, quality=92)


def fetch(args: argparse.Namespace) -> None:
    manifest = load_manifest(Path(args.manifest))
    images = manifest["images"]
    if args.tiny:
        images = tiny_subset(images, args.tiny)
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)

    with ThreadPoolExecutor(max_workers=16) as ex:
        paths = list(ex.map(lambda e: download(e["file"], e["sha256"]), images))

    for e, src in zip(images, paths, strict=True):
        img_dir, lbl_dir = out / "images" / e["split"], out / "labels" / e["split"]
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)
        apply_variant(src, img_dir / e["file"], e.get("variant", "normal"), int(e["id"]))
        lines = [f"{int(c)} {x} {y} {w} {h}" for c, x, y, w, h in e["labels"]]
        (lbl_dir / e["file"].replace(".jpg", ".txt")).write_text("\n".join(lines) + "\n", encoding="utf-8")

    data_yaml = (
        f"path: {out.resolve().as_posix()}\n"
        "train: images/train\nval: images/val\ntest: images/test\n"
        f"names: {json.dumps(dict(enumerate(manifest['classes'])))}\n"
    )
    (out / "data.yaml").write_text(data_yaml, encoding="utf-8")
    counts = {s: sum(e["split"] == s for e in images) for s in SPLITS}
    print(f"dataset at {out}: {counts}")


def add_batch(args: argparse.Namespace) -> None:
    manifest_path = Path(getattr(args, "manifest", MANIFEST))
    pool_path = Path(getattr(args, "pool", POOL))
    split = getattr(args, "split", "train")
    variant = getattr(args, "variant", "normal")
    manifest, pool = load_manifest(manifest_path), load_manifest(pool_path)
    if not pool["batches"]:
        sys.exit("pool is empty: no reserved batches left")
    batch = pool["batches"].pop(0)
    name = batch["batch"] if variant == "normal" else f"{batch['batch']}-{variant}"
    known = {e["id"] for e in manifest["images"]}
    new = []
    for e in batch["images"]:
        if e["id"] in known:
            continue
        entry = {**e, "split": split, "batch": name}
        if variant != "normal":
            entry["variant"] = variant
        new.append(entry)
    manifest["images"] = sorted(manifest["images"] + new, key=lambda e: (e["split"], e["id"]))
    _write_json(manifest_path, manifest)
    _write_json(pool_path, pool)
    print(f"added {name}: {len(new)} {split} images ({variant}); {len(pool['batches'])} batches left")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build-manifest")
    b.add_argument("--annotations", default=str(ROOT / ".cache" / "annotations_trainval2017.zip"))
    b.add_argument("--n", type=int, default=500)
    b.add_argument("--seed", type=int, default=42)
    b.add_argument("--pool-batches", type=int, default=4)
    b.add_argument("--batch-size", type=int, default=50)
    f = sub.add_parser("fetch")
    f.add_argument("--manifest", default=str(MANIFEST))
    f.add_argument("--out", default=str(ROOT / "datasets" / "vehicles"))
    f.add_argument("--tiny", type=int, default=0, help="only N images (CI)")
    a = sub.add_parser("add-batch")
    a.add_argument("--split", choices=["train", "test"], default="train")
    a.add_argument("--variant", choices=VARIANTS, default="normal")
    a.add_argument("--manifest", default=str(MANIFEST))
    a.add_argument("--pool", default=str(POOL))
    args = p.parse_args(argv)
    {"build-manifest": build_manifest, "fetch": fetch, "add-batch": add_batch}[args.cmd](args)


if __name__ == "__main__":
    main()
