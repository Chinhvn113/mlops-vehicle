#!/usr/bin/env python3
"""Short, freely licensed road-traffic videos for demos (portal video predict, drift traffic).

No labels: these clips are never used for training or evaluation, only to show the model
working on video and to feed scripts/drift_demo.py with frames that are not from the test set.

Sub-commands
------------
build-list  query Wikimedia Commons (category "Videos of road traffic"), keep clips whose licence
            allows redistribution with attribution (CC0, public domain, CC BY, CC BY-SA) and that fit
            the size / resolution / duration limits; write ``data/videos.json`` (committed: titles,
            URLs, SHA-1, licence, author). Review the list before committing it.
fetch       download the listed clips to ``datasets/videos/`` (git-ignored), verify SHA-1,
            write ``datasets/videos/ATTRIBUTION.md``.
frames      extract one JPEG every N seconds from each clip into ``datasets/video_frames/``,
            usable as ``drift_demo.py --images datasets/video_frames``. Needs OpenCV
            (requirements/train.txt).

Licences stay with the authors: keep ATTRIBUTION.md next to any copy you show or share.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIST = ROOT / "data" / "videos.json"
VIDEO_DIR = ROOT / "datasets" / "videos"
FRAME_DIR = ROOT / "datasets" / "video_frames"
API = "https://commons.wikimedia.org/w/api.php"
CATEGORY = "Category:Videos of road traffic"
# Wikimedia asks for a descriptive User-Agent; no personal contact details on purpose.
USER_AGENT = "mlops-vehicle-demo-videos/0.1 (course project; python-urllib)"
LICENCE_OK = re.compile(r"^(CC0|Public domain|CC BY(-SA)? \d\.\d)", re.IGNORECASE)
MIMES = {"video/webm", "application/ogg", "video/ogg"}


def _get(url: str, timeout: int = 60):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not (parts.hostname or "").endswith(".wikimedia.org"):
        raise ValueError(f"refusing non-Wikimedia URL: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 (checked above)
    return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 (checked above)


def _api(params: dict) -> dict:
    query = urllib.parse.urlencode({"format": "json", "formatversion": "2", **params})
    with _get(f"{API}?{query}") as resp:
        return json.load(resp)


def _plain(value: str) -> str:
    """Commons extmetadata is HTML: keep the text only."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", value or ""))).strip()


def _seconds(info: dict) -> float:
    meta = {m["name"]: m["value"] for m in info.get("metadata") or []}
    for key in ("playtime_seconds", "length"):
        try:
            return float(meta[key])
        except (KeyError, TypeError, ValueError):
            continue
    return 0.0


def to_entry(page: dict) -> dict | None:
    """Commons API page -> list entry, or None when the file is not usable."""
    info = (page.get("imageinfo") or [None])[0]
    if not info:
        return None
    ext = info.get("extmetadata") or {}
    licence = _plain(ext.get("LicenseShortName", {}).get("value", ""))
    if info.get("mime") not in MIMES or not LICENCE_OK.match(licence):
        return None
    return {
        "title": page["title"],
        "url": info["url"],
        "page": info["descriptionurl"],
        "sha1": info["sha1"],
        "bytes": info["size"],
        "width": info.get("width", 0),
        "height": info.get("height", 0),
        "seconds": round(_seconds(info), 1),
        "licence": licence,
        "licence_url": _plain(ext.get("LicenseUrl", {}).get("value", "")),
        "author": _plain(ext.get("Artist", {}).get("value", "")) or "unknown",
    }


def select(entries: list[dict], max_mb: float, min_height: int, min_s: float, max_s: float) -> list[dict]:
    keep = [
        e
        for e in entries
        if e["bytes"] <= max_mb * 1e6 and e["height"] >= min_height and min_s <= e["seconds"] <= max_s
    ]
    return sorted(keep, key=lambda e: e["title"])


def build_list(args: argparse.Namespace) -> None:
    entries, cont = [], {}
    while True:
        data = _api(
            {
                "action": "query",
                "generator": "categorymembers",
                "gcmtitle": args.category,
                "gcmtype": "file",
                "gcmlimit": "50",
                "prop": "imageinfo",
                "iiprop": "url|size|mime|sha1|extmetadata|metadata",
                "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist",
                **cont,
            }
        )
        entries += [e for p in data.get("query", {}).get("pages", []) if (e := to_entry(p))]
        if "continue" not in data:
            break
        cont = data["continue"]
        time.sleep(0.5)  # be polite to the API

    chosen = select(entries, args.max_mb, args.min_height, args.min_seconds, args.max_seconds)
    if args.exclude:
        chosen = [e for e in chosen if not re.search(args.exclude, e["title"], re.IGNORECASE)]
    LIST.write_text(
        json.dumps(
            {
                "source": f"Wikimedia Commons, {args.category}",
                "filters": {k: v for k, v in vars(args).items() if k != "cmd"},
                "videos": chosen,
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    minutes = sum(e["seconds"] for e in chosen) / 60
    mb = sum(e["bytes"] for e in chosen) / 1e6
    print(f"{len(chosen)} of {len(entries)} licensed clips kept ({minutes:.1f} min, {mb:.0f} MB) -> {LIST}")


def _sha1(path: Path) -> str:
    h = hashlib.sha1()  # noqa: S324 (Commons publishes SHA-1; integrity check, not security)
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def local_name(entry: dict) -> str:
    return re.sub(r"[^\w.-]+", "_", entry["title"].removeprefix("File:"))


def download(entry: dict, out: Path, retries: int = 4) -> Path:
    target = out / local_name(entry)
    if target.is_file() and _sha1(target) == entry["sha1"]:
        return target
    tmp = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, retries + 1):
        try:
            with _get(entry["url"], timeout=120) as resp, tmp.open("wb") as fh:
                shutil.copyfileobj(resp, fh)
            break
        except OSError as exc:
            if attempt == retries:
                raise RuntimeError(f"download failed for {entry['url']}: {exc}") from exc
            time.sleep(2 * attempt)
    if _sha1(tmp) != entry["sha1"]:
        tmp.unlink()
        raise RuntimeError(f"SHA-1 mismatch for {entry['title']}")
    tmp.replace(target)
    return target


def attribution(entries: list[dict]) -> str:
    lines = ["# Video attribution", "", "Source: Wikimedia Commons. Files are unmodified.", ""]
    for e in entries:
        lic = f"[{e['licence']}]({e['licence_url']})" if e["licence_url"] else e["licence"]
        lines.append(f"- [{e['title'].removeprefix('File:')}]({e['page']}) by {e['author']}, {lic}")
    return "\n".join(lines) + "\n"


def fetch(args: argparse.Namespace) -> None:
    entries = json.loads(Path(args.list).read_text(encoding="utf-8"))["videos"]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for i, e in enumerate(entries, 1):
        path = download(e, out)
        print(f"[{i}/{len(entries)}] {path.name} ({e['bytes'] / 1e6:.1f} MB, {e['licence']})")
    (out / "ATTRIBUTION.md").write_text(attribution(entries), encoding="utf-8")
    print(f"{len(entries)} clips in {out}")


def frames(args: argparse.Namespace) -> None:
    import cv2  # train/dev requirement only; the other sub-commands are stdlib

    src, out = Path(args.videos), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    for video in sorted(p for p in src.iterdir() if p.suffix.lower() in {".webm", ".ogv", ".ogg"}):
        cap = cv2.VideoCapture(str(video))
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        step = max(1, round(fps * args.every))
        index = saved = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if index % step == 0:
                h, w = frame.shape[:2]
                if w > args.max_width:
                    frame = cv2.resize(frame, (args.max_width, round(h * args.max_width / w)))
                cv2.imwrite(str(out / f"{video.stem}_{index:06d}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
                saved += 1
            index += 1
        cap.release()
        if saved == 0:
            print(f"warning: no frame decoded from {video.name}", file=sys.stderr)
        total += saved
    print(f"{total} frames in {out}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build-list")
    b.add_argument("--category", default=CATEGORY)
    b.add_argument("--max-mb", type=float, default=40)
    b.add_argument("--min-height", type=int, default=480)
    b.add_argument("--min-seconds", type=float, default=5)
    b.add_argument("--max-seconds", type=float, default=300)
    b.add_argument("--exclude", default="", help="regex on titles to drop (clips with no vehicles)")
    f = sub.add_parser("fetch")
    f.add_argument("--list", default=str(LIST))
    f.add_argument("--out", default=str(VIDEO_DIR))
    fr = sub.add_parser("frames")
    fr.add_argument("--videos", default=str(VIDEO_DIR))
    fr.add_argument("--out", default=str(FRAME_DIR))
    fr.add_argument("--every", type=float, default=2.0, help="seconds between frames")
    fr.add_argument("--max-width", type=int, default=1280)
    args = p.parse_args(argv)
    {"build-list": build_list, "fetch": fetch, "frames": frames}[args.cmd](args)


if __name__ == "__main__":
    main()
