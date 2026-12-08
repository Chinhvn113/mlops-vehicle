#!/usr/bin/env python3
"""Generate prediction traffic for dashboards and drift alerts (issue #13).

Modes
-----
normal  original test images
dark    brightness x0.15 -> mean luminance well below the 0.25 InputDriftDark threshold
blur    Gaussian blur r=8 -> sharpness below the 3.0 InputDriftBlurry threshold
noise   strong Gaussian noise -> lower detection confidence
mixed   random choice of the above per request

Drift alerts need >= 30 images in 10 min and the condition must hold for 2 min, e.g.:
    python scripts/drift_demo.py --mode dark --count 60 --rate 0.2      # ~5 min
"""

from __future__ import annotations

import argparse
import io
import os
import random
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_test import post_image  # noqa: E402  (stdlib multipart helper)

ROOT = Path(__file__).resolve().parents[1]
MODES = ("normal", "dark", "blur", "noise")


def transform(image: Image.Image, mode: str, rng: random.Random) -> Image.Image:
    image = image.convert("RGB")
    if mode == "dark":
        return ImageEnhance.Brightness(image).enhance(0.15)
    if mode == "blur":
        return image.filter(ImageFilter.GaussianBlur(radius=8))
    if mode == "noise":
        arr = np.asarray(image, dtype=np.float32)
        noise = np.random.default_rng(rng.randrange(2**32)).normal(0, 60, arr.shape)
        return Image.fromarray(np.clip(arr + noise, 0, 255).astype(np.uint8))
    return image


def to_jpeg(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--api-key", default=os.environ.get("API_KEY", ""))
    p.add_argument("--images", default=str(ROOT / "datasets" / "vehicles" / "images" / "test"))
    p.add_argument("--mode", choices=[*MODES, "mixed"], default="normal")
    p.add_argument("--count", type=int, default=60)
    p.add_argument("--rate", type=float, default=2.0, help="requests per second")
    p.add_argument("--seed", type=int, default=0)
    a = p.parse_args(argv)

    files = sorted(Path(a.images).glob("*.jpg"))
    if not files:
        print(f"no .jpg images in {a.images} (run `make data` first)", file=sys.stderr)
        return 2
    if not a.api_key:
        print("API key missing: pass --api-key or set API_KEY", file=sys.stderr)
        return 2

    rng = random.Random(a.seed)  # noqa: S311 (reproducible traffic, not crypto)
    url = a.url.rstrip("/") + "/predict"
    ok = failed = 0
    latencies: list[float] = []
    n_dets: list[int] = []
    top_conf: list[float] = []
    interval = 1.0 / a.rate if a.rate > 0 else 0.0

    for i in range(a.count):
        start = time.monotonic()
        mode = rng.choice(MODES) if a.mode == "mixed" else a.mode
        with Image.open(files[i % len(files)]) as img:
            payload = to_jpeg(transform(img, mode, rng))
        try:
            status, body = post_image(url, a.api_key, payload)
        except OSError as exc:
            status, body = 0, {"error": str(exc)}
        if status == 200:
            ok += 1
            latencies.append(body["latency_ms"])
            n_dets.append(len(body["detections"]))
            top_conf.append(max((d["confidence"] for d in body["detections"]), default=0.0))
        else:
            failed += 1
            print(f"request {i + 1}: HTTP {status} {str(body)[:120]}", file=sys.stderr)
        time.sleep(max(0.0, interval - (time.monotonic() - start)))

    total = ok + failed
    print(f"mode={a.mode} requests={total} ok={ok} failed={failed}")
    if ok:
        empty = sum(n == 0 for n in n_dets) / ok
        print(
            f"latency_ms mean={statistics.mean(latencies):.1f}"
            f" | detections/image mean={statistics.mean(n_dets):.2f}"
            f" | no-detection={empty:.0%} | top confidence mean={statistics.mean(top_conf):.3f}"
        )
    return 1 if total == 0 or failed / total > 0.05 else 0


if __name__ == "__main__":
    sys.exit(main())
