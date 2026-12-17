"""Vietnamese voice-over for a story: one wav per caption, read word for word (VieNeu-TTS v3 Turbo).

    uvx --python 3.11 --with vieneu --with "tokenizers<0.22" python tools/demo_video/voice.py \
        --story story_cam --out DIR [--voice "Ngọc Huyền"]

The on-screen caption stays as written; only symbols a reader would say differently are rewritten for the
voice (spoken()). DIR/index.json maps each caption to its wav and length; build.py --voice DIR uses it.
Wavs are cached by the spoken text, so editing one caption re-synthesises only that line.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import re
import sys
import wave
from pathlib import Path

# exact phrases the TTS misreads (file names, video timestamps, hashes)
PHRASES = [
    ("deploy/release.env", "file release chấm e en vi"),
    ("release.env", "file release chấm e en vi"),
    ("ct.yml", "workflow CT"),
    ("app/", "thư mục app"),
    ("lint + unit + contract tests", "lint, unit và contract tests"),
    ("ci-ok", "xi ai ô kê"),
    ("GIT_SHA", "git sha"),
    ("vehicle_yolo11n_cam", "model vehicle, yolo 11 n, cam,"),
    ("8243bac", "8 2 4 3 B A C"),
    ("18:30 đến 19:35", "phút 18 giây 30 đến phút 19 giây 35"),
    ("15:00 đến 18:00", "phút 15 đến phút 18"),
    (" ms", " mili giây"),
    ("rev ", "revision "),
]


def spoken(text: str) -> str:
    """What the voice says for a caption: the same words, symbols spelled out."""
    t = text
    for a, b in PHRASES:
        t = t.replace(a, b)
    t = re.sub(r"#(\d+)", r"số \1", t)
    t = re.sub(r"\bPR\b", "pull request", t)
    t = re.sub(r"\b(\d{1,2}):(\d\d):00\b", r"\1 giờ \2 phút", t)
    t = re.sub(r"\b(\d{1,2}):(\d\d):(\d\d)\b", r"\1 giờ \2 phút \3 giây", t)
    t = re.sub(r"\bv(\d+)\b", r"version \1", t)
    t = t.replace("_", " ").replace(" (", ", ").replace("(", ", ").replace(")", ",").replace("×", "nhân ")
    return re.sub(r"\s+", " ", t).strip()


def wav_seconds(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--story", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--voice", default="Ngọc Huyền")
    ap.add_argument("--dry-run", action="store_true", help="print the spoken text only")
    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).parent))
    caps = [c for sc in importlib.import_module(a.story).scenes() for c in sc.get("cap", [])]
    if a.dry_run:
        for c in caps:
            print(spoken(c))
        return
    from vieneu import Vieneu

    a.out.mkdir(parents=True, exist_ok=True)
    tts, index = Vieneu(), {}
    for n, c in enumerate(caps, 1):
        say = spoken(c)
        f = a.out / (hashlib.sha256(f"{a.voice}|{say}".encode()).hexdigest()[:16] + ".wav")
        if not f.exists():
            tts.save(tts.infer(say, voice=a.voice), str(f))
        index[c] = {"wav": f.name, "seconds": round(wav_seconds(f), 3), "spoken": say}
        print(f"{n}/{len(caps)} {index[c]['seconds']:5.1f}s {say[:70]}", flush=True)
    (a.out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
