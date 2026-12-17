"""Full-page screenshots of public pages (GitHub runs and PRs, local MLflow) for the demo video.

python tools/demo_video/capture.py OUT_DIR name=url [name=url ...] [--chromium PATH]
"""

from __future__ import annotations

import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("pages", nargs="+", help="name=url")
    ap.add_argument("--chromium")
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--scale", type=float, default=1.5)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=a.chromium)
        pg = b.new_page(
            viewport={"width": a.width, "height": 900}, device_scale_factor=a.scale, color_scheme="light"
        )
        for item in a.pages:
            name, url = item.split("=", 1)
            pg.goto(
                url,
                wait_until="load" if "127.0.0.1" in url or "localhost" in url else "networkidle",
                timeout=60000,
            )
            pg.wait_for_timeout(2500)
            pg.add_style_tag(
                content=".js-notification-shelf, .flash-full, [data-testid=cookie-banner] {display:none!important}"
            )
            pg.screenshot(path=str(out / f"{name}.png"), full_page=True)
            print("captured", name)
        b.close()


if __name__ == "__main__":
    main()
