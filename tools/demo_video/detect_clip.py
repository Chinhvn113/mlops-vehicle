"""Run every frame of a clip through a running API (POST /predict) and save the detections as JSON.

    python tools/demo_video/detect_clip.py CLIP.mp4 OUT.json --url http://localhost:8000 --api-key ... \
        [--fps 30] [--mode normal|dark|blur] [--start 0 --seconds 40]

Frames are degraded like scripts/drift_demo.py (dark: brightness x0.15, blur: Gaussian r=8) so the
drift panels of the video use exactly what the API saw.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import io
import json
import subprocess
from pathlib import Path

import httpx
import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

W, H = 1280, 720  # frames sent to the API (boxes come back in these pixels)


def frames(clip: str, fps: float, start: float, seconds: float):
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-ss",
        str(start),
        "-t",
        str(seconds),
        "-i",
        clip,
        "-vf",
        f"fps={fps},scale={W}:{H}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as p:
        while chunk := p.stdout.read(W * H * 3):
            yield Image.fromarray(np.frombuffer(chunk, np.uint8).reshape(H, W, 3))


def degrade(im: Image.Image, mode: str) -> Image.Image:
    if mode == "dark":
        return ImageEnhance.Brightness(im).enhance(0.15)
    if mode == "blur":
        return im.filter(ImageFilter.GaussianBlur(8))
    return im


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("clip")
    ap.add_argument("out")
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--api-key", required=True)
    ap.add_argument("--fps", type=float, default=30)
    ap.add_argument("--mode", default="normal", choices=["normal", "dark", "blur"])
    ap.add_argument("--start", type=float, default=0)
    ap.add_argument("--seconds", type=float, default=600)
    a = ap.parse_args()

    client = httpx.Client(timeout=60, headers={"X-API-Key": a.api_key})

    def predict(im: Image.Image) -> dict:
        buf = io.BytesIO()
        degrade(im, a.mode).save(buf, "JPEG", quality=90)
        r = client.post(f"{a.url}/predict", files={"file": ("f.jpg", buf.getvalue(), "image/jpeg")})
        r.raise_for_status()
        return r.json()

    with cf.ThreadPoolExecutor(4) as ex:
        results = list(ex.map(predict, frames(a.clip, a.fps, a.start, a.seconds)))
    out = {"size": [W, H], "fps": a.fps, "mode": a.mode, "start": a.start, "frames": results}
    Path(a.out).write_text(json.dumps(out))
    n = [len(r["detections"]) for r in results]
    print(
        f"{a.mode}: {len(results)} frames, mean {sum(n) / len(n):.2f} detections/frame, "
        f"mean latency {sum(r['latency_ms'] for r in results) / len(results):.0f} ms"
    )


if __name__ == "__main__":
    main()
