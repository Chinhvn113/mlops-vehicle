"""Detection dataset from one fixed traffic camera: frames cut out of a video, split by time.

The test split is the exact stretch of video the demo plays (so the model is judged on the footage
people watch), and no frame near it is ever used for training: consecutive frames are near-duplicates,
so splitting at random would leak the test set into training.

    build   cut frames at the planned timestamps, label them with a large COCO model (teacher),
            add a darkened copy of some frames (same labels: darkening does not move a car) and
            write the manifest (committed: timestamps, hashes, labels) plus the dataset
    fetch   re-cut the frames listed in a manifest from the same video file and verify their hashes

Frames are never committed (datasets/ is git-ignored): the video is not ours to redistribute.
Teacher labels are not human ground truth; the manifest says so (``labels_from``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLASSES = ["bicycle", "car", "motorcycle", "bus", "truck"]
COCO_TO_OURS = {1: 0, 2: 1, 3: 2, 5: 3, 7: 4}  # COCO class index (0-based) -> our class index
NIGHT_BRIGHTNESS = 0.15  # same as the demo's night mode and scripts/drift_demo.py --mode dark

# Seconds into the video. 18:30-19:35 is the clip the demo plays; 30 s buffers on both sides.
PLAN = {
    "train": {"ranges": [(0, 900), (1260, 2090)], "step": 3.0, "night_every": 3},
    "val": {"ranges": [(900, 1080)], "step": 4.0, "night_every": 2},
    "test": {"ranges": [(1110, 1175)], "step": 1.0, "night_every": 1},
}


def plan(duration: float) -> list[tuple[str, float, bool]]:
    """(split, t, also_night) for every frame to cut."""
    out = []
    for split, cfg in PLAN.items():
        k = 0
        for a, b in cfg["ranges"]:
            t = float(a)
            while t < min(b, duration - 0.5):
                out.append((split, round(t, 2), k % cfg["night_every"] == 0))
                k += 1
                t += cfg["step"]
    return out


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cut(video: Path, times: list[float], out_dir: Path) -> dict[float, Path]:
    """One JPEG per timestamp (OpenCV seek by milliseconds; deterministic for a given file and build)."""
    import cv2

    out_dir.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        sys.exit(f"cannot open {video}")
    done = {}
    for t in sorted(times):
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
        ok, frame = cap.read()
        if not ok:
            continue
        path = out_dir / f"f{int(round(t * 100)):07d}.jpg"
        cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
        done[t] = path
    cap.release()
    return done


def darken(src: Path, dst: Path) -> None:
    from PIL import Image, ImageEnhance

    with Image.open(src) as im:
        ImageEnhance.Brightness(im.convert("RGB")).enhance(NIGHT_BRIGHTNESS).save(dst, quality=92)


def label(teacher: str, paths: list[Path], imgsz: int, conf: float) -> dict[Path, list[list[float]]]:
    """YOLO-format labels [cls, cx, cy, w, h] (normalised) from the teacher model, vehicles only."""
    from ultralytics import YOLO

    model = YOLO(teacher)
    labels: dict[Path, list[list[float]]] = {}
    for i in range(0, len(paths), 16):
        batch = paths[i : i + 16]
        for path, r in zip(
            batch,
            model.predict([str(p) for p in batch], imgsz=imgsz, conf=conf, verbose=False, device="cpu"),
            strict=True,
        ):
            rows = []
            for c, xywhn in zip(r.boxes.cls.tolist(), r.boxes.xywhn.tolist(), strict=True):
                if int(c) in COCO_TO_OURS:
                    rows.append([COCO_TO_OURS[int(c)], *(round(v, 6) for v in xywhn)])
            labels[path] = rows
        print(f"labelled {min(i + 16, len(paths))}/{len(paths)}", flush=True)
    return labels


def write_dataset(out: Path, entries: list[dict], frames: Path) -> None:
    import shutil

    for e in entries:
        img_dir, lbl_dir = out / "images" / e["split"], out / "labels" / e["split"]
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)
        src = frames / e["source_frame"]
        if e["variant"] == "night":
            darken(src, img_dir / e["file"])
        else:
            shutil.copyfile(src, img_dir / e["file"])
        (lbl_dir / e["file"].replace(".jpg", ".txt")).write_text(
            "".join(f"{int(r[0])} {r[1]} {r[2]} {r[3]} {r[4]}\n" for r in e["labels"]), encoding="utf-8"
        )
    (out / "data.yaml").write_text(
        f"path: {out.resolve().as_posix()}\ntrain: images/train\nval: images/val\ntest: images/test\n"
        f"names: {json.dumps({str(i): n for i, n in enumerate(CLASSES)})}\n",
        encoding="utf-8",
    )


def build(args: argparse.Namespace) -> None:
    import cv2

    video = Path(args.video)
    cap = cv2.VideoCapture(str(video))
    duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / max(cap.get(cv2.CAP_PROP_FPS), 1.0)
    cap.release()
    todo = plan(duration)
    frames_dir = Path(args.out) / "_frames"
    cut_at = cut(video, [t for _, t, _ in todo], frames_dir)
    labels = label(args.teacher, list(cut_at.values()), args.imgsz, args.conf)

    entries = []
    for split, t, night in todo:
        if t not in cut_at:
            continue
        src = cut_at[t]
        for variant in ("normal", "night") if night else ("normal",):
            name = src.stem + ("_night" if variant == "night" else "") + ".jpg"
            entries.append(
                {
                    "id": f"{src.stem}{'n' if variant == 'night' else ''}",
                    "file": name,
                    "split": split,
                    "t": t,
                    "variant": variant,
                    "source_frame": src.name,
                    "frame_sha256": sha256(src),
                    "labels": labels[src],
                }
            )
    write_dataset(Path(args.out), entries, frames_dir)
    for e in entries:  # hash of what training and evaluation actually read
        e["sha256"] = sha256(Path(args.out) / "images" / e["split"] / e["file"])
    manifest = {
        "version": 1,
        "source": {
            "title": args.title,
            "url": args.url,
            "video_sha256": sha256(video),
            "note": "frames are cut locally from this video and never committed",
        },
        "labels_from": (
            f"teacher {args.teacher} (COCO), imgsz {args.imgsz}, conf {args.conf}; not human-checked"
        ),
        "classes": CLASSES,
        "plan": PLAN,
        "night_brightness": NIGHT_BRIGHTNESS,
        "images": entries,
    }
    Path(args.manifest).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    counts = {s: sum(e["split"] == s for e in entries) for s in PLAN}
    boxes = {s: sum(len(e["labels"]) for e in entries if e["split"] == s) for s in PLAN}
    print(f"manifest {args.manifest}: images {counts}, labelled vehicles {boxes}")


def fetch(args: argparse.Namespace) -> None:
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    video = Path(args.video)
    if sha256(video) != manifest["source"]["video_sha256"]:
        sys.exit(f"{video} is not the video this manifest was built from (sha256 differs)")
    frames_dir = Path(args.out) / "_frames"
    cut(video, sorted({e["t"] for e in manifest["images"]}), frames_dir)
    write_dataset(Path(args.out), manifest["images"], frames_dir)
    bad = [
        e["file"]
        for e in manifest["images"]
        if sha256(Path(args.out) / "images" / e["split"] / e["file"]) != e["sha256"]
    ]
    if bad:
        print(
            f"warning: {len(bad)} frames differ from the manifest (other OpenCV/JPEG build?), e.g. {bad[:3]}"
        )
    print(f"dataset at {args.out}: {len(manifest['images'])} images")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--video", required=True)
    b.add_argument("--out", default=str(ROOT / "datasets" / "video_cam"))
    b.add_argument("--manifest", default=str(ROOT / "data" / "video_manifest.json"))
    b.add_argument("--teacher", default="yolo11x.pt")
    b.add_argument("--imgsz", type=int, default=1280)
    b.add_argument("--conf", type=float, default=0.35)
    b.add_argument(
        "--title", default="4K Road traffic video for object detection and tracking (StraMS, YouTube)"
    )
    b.add_argument("--url", default="https://www.youtube.com/watch?v=QuUxHIVUoaY")
    f = sub.add_parser("fetch")
    f.add_argument("--video", required=True)
    f.add_argument("--manifest", default=str(ROOT / "data" / "video_manifest.json"))
    f.add_argument("--out", default=str(ROOT / "datasets" / "video_cam"))
    a = p.parse_args(argv)
    build(a) if a.cmd == "build" else fetch(a)


if __name__ == "__main__":
    main()
