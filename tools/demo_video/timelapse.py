"""Record a page as a time-lapse: one screenshot every N seconds, with the wall-clock time of each.

    python tools/demo_video/timelapse.py --url http://127.0.0.1:8095/flow --out DIR [--every 5]
        [--until-file DIR/STOP] [--max-minutes 90] [--chromium PATH]

Writes DIR/f00001.jpg ... and DIR/times.json ([unix seconds per frame]). Stops when the
--until-file appears or after --max-minutes. build.py turns DIR into a sped-up scene.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--every", type=float, default=5.0)
    ap.add_argument("--until-file", type=Path)
    ap.add_argument("--max-minutes", type=float, default=90)
    ap.add_argument("--width", type=int, default=1600)
    ap.add_argument("--height", type=int, default=1000)
    ap.add_argument("--chromium")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    times_file = a.out / "times.json"
    times: list[float] = json.loads(times_file.read_text()) if times_file.exists() else []
    end = time.time() + a.max_minutes * 60
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=a.chromium)
        pg = b.new_page(viewport={"width": a.width, "height": a.height}, device_scale_factor=1.2)
        pg.goto(a.url, wait_until="load")
        pg.wait_for_timeout(6000)  # first poll of every source
        while time.time() < end and not (a.until_file and a.until_file.exists()):
            t = time.time()
            pg.screenshot(
                path=str(a.out / f"f{len(times) + 1:05d}.jpg"), full_page=True, type="jpeg", quality=82
            )
            times.append(t)
            times_file.write_text(json.dumps(times))
            time.sleep(max(0.0, a.every - (time.time() - t)))
        b.close()
    print(f"{len(times)} frames in {a.out}")


if __name__ == "__main__":
    main()
