"""Build the pipeline demo video (1920x1080, 30 fps, burned-in Vietnamese captions + .srt).

    python tools/demo_video/build.py --assets DIR --clip CLIP.mp4 --out docs/demo/pipeline-demo.mp4 \
        [--chromium PATH] [--only 0,5,7]

DIR holds what the scenes show, all captured from real runs (docs/demo/README.md):
  shots/*.png            GitHub run / PR pages, MLflow (tools/demo_video/capture.py)
  det_normal.json        detections for every frame of CLIP (tools/demo_video/detect_clip.py)
  det_normal12.json, det_dark.json, det_blur.json   same 12 s, three input conditions
  ui.webm                screen recording of /demo
  ct_result.json, cd_push.log, dataset.txt, fetch.txt   terminal output
Needs: ffmpeg with libass, Playwright + Chromium, Pillow, numpy. Fonts: DejaVu Sans.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).parent))

W, H, FPS = 1920, 1080, 30
CONTENT_H = 940  # bottom 140 px is the caption band
LANES = {
    "Infra": "#e8eaf0",
    "CI": "#4cc9f0",
    "CT": "#b388ff",
    "CD": "#3ecf8e",
    "Serving": "#ffb000",
    "Monitoring": "#ff7eb6",
    "Code": "#e8eaf0",
}
CLASS_COLORS = {
    "car": "#ffb000",
    "truck": "#4cc9f0",
    "bus": "#b388ff",
    "motorcycle": "#3ecf8e",
    "bicycle": "#ff7eb6",
}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
X264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS)]


def cap_seconds(text: str) -> float:
    return max(3.8, len(text) / 14.5 + 1.0)


# ---------------------------------------------------------------- HTML slides

CSS = """
* { box-sizing: border-box; margin: 0; }
body { width: 1920px; height: 1080px; background: #0d1117; color: #e8eaf0;
       font-family: 'DejaVu Sans', sans-serif; overflow: hidden; position: relative; }
.bar { position: absolute; top: 0; left: 0; right: 0; height: 70px; display: flex; align-items: center;
       gap: 18px; padding: 0 48px; border-bottom: 1px solid #262c36; background: #0f141b; }
.chip { padding: 6px 16px; border-radius: 999px; font-weight: 700; font-size: 22px; color: #0d1117; }
.bar .t { font-size: 24px; color: #9aa4b5; }
.main { position: absolute; top: 70px; left: 0; right: 0; height: 870px; padding: 48px 64px; }
h1 { font-size: 64px; } h2 { font-size: 44px; margin-bottom: 18px; } .sub { font-size: 30px; color: #9aa4b5; }
.flow { display: flex; gap: 14px; align-items: stretch; margin: 20px 0 46px; }
.node { flex: 1; min-height: 120px; border: 2px solid #2f3744; border-radius: 14px; padding: 14px 12px;
        font-size: 24px; line-height: 1.25; color: #7d8696; display: flex; flex-direction: column; gap: 8px;
        position: relative; background: #121821; }
.node .k { font-size: 16px; letter-spacing: .06em; text-transform: uppercase; }
.node.done { color: #b8c0cc; border-color: #3a4352; }
.node.done .k::after { content: ' ✓'; color: #3ecf8e; }
.node.on { color: #0d1117; font-weight: 700; transform: translateY(-6px); box-shadow: 0 10px 30px rgba(0,0,0,.5); }
.card { border: 1px solid #2f3744; border-radius: 16px; padding: 30px 36px; background: #121821; }
.card h3 { font-size: 46px; margin-bottom: 26px; }
.row { display: grid; grid-template-columns: 200px 1fr; gap: 20px; font-size: 34px; line-height: 1.4; margin: 18px 0; }
.row b { color: #9aa4b5; font-weight: 400; font-size: 27px; padding-top: 6px; }
code, .mono { font-family: 'DejaVu Sans Mono', monospace; }
.term { position: absolute; top: 120px; left: 110px; right: 110px; height: 790px; background: #0a0c10;
        border: 1px solid #2f3744; border-radius: 14px; overflow: hidden; }
.term .tb { height: 44px; background: #161b22; display: flex; align-items: center; gap: 9px; padding: 0 18px; }
.term .tb i { width: 13px; height: 13px; border-radius: 50%; display: inline-block; }
.term .tb span { color: #9aa4b5; font-size: 18px; margin-left: 14px; }
.term pre { font-family: 'DejaVu Sans Mono', monospace; font-size: 21px; line-height: 1.42; padding: 20px 26px;
            color: #c9d1d9; white-space: pre-wrap; }
.p { color: #3ecf8e; } .c { color: #7d8696; } .g { color: #3ecf8e; font-weight: 700; }
"""


def page(body: str, lane: str | None = None, title: str = "") -> str:
    bar = ""
    if lane:
        bar = (
            f'<div class="bar"><span class="chip" style="background:{LANES[lane]}">{lane}</span>'
            f'<span class="t">{html.escape(title)}</span></div>'
        )
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{bar}{body}</body></html>"


def html_title(sc: dict) -> str:
    return page(f"""<div class="main" style="display:flex;flex-direction:column;justify-content:center;gap:28px">
      <div class="sub mono" style="color:#ffb000">Chinhvn113/mlops-vehicle · 15/12/2026</div>
      <h1 style="font-size:92px">{html.escape(sc["title"])}</h1>
      <div class="sub" style="font-size:38px">{html.escape(sc["sub"])}</div>
      <div style="display:flex;gap:16px;margin-top:30px">{
        "".join(f'<span class="chip" style="background:{c}">{k}</span>' for k, c in LANES.items())
    }</div></div>""")


def html_section(sc: dict) -> str:
    c = LANES[sc["lane"]]
    return page(f"""<div class="main" style="display:flex;flex-direction:column;justify-content:center;gap:26px">
      <div style="width:120px;height:10px;background:{c};border-radius:5px"></div>
      <h1 style="font-size:84px;color:{c}">{html.escape(sc["title"])}</h1>
      <div class="sub" style="font-size:38px">{html.escape(sc["sub"])}</div></div>""")


def html_node(sc: dict) -> str:
    nodes, i, lane = sc["nodes"], sc["i"], sc["lane"]
    c = LANES[lane]
    chips = []
    for j, n in enumerate(nodes):
        cls = "on" if j == i else "done" if j < i else ""
        style = f'style="background:{c};border-color:{c}"' if j == i else ""
        k = "trigger" if j == 0 else f"node {j}"
        chips.append(
            f'<div class="node {cls}" {style}><span class="k">{k}</span>{html.escape(n["name"])}</div>'
        )
    n = nodes[i]
    head = "Trigger" if i == 0 else f"Node {i}/{len(nodes) - 1}"
    rows = [("Làm gì", n["what"]), ("Vào → Ra", n["io"]), ("Nếu lỗi", n["fail"]), ("Ở đâu", n["where"])]
    rows_html = "".join(
        f'<div class="row"><b>{k}</b><div{" class=mono" if k == "Ở đâu" else ""}>{html.escape(v)}</div></div>'
        for k, v in rows
        if v != "—"
    )
    title = {
        "CI": "ci.yml · chạy trên mọi PR",
        "CT": "ct.yml · huấn luyện liên tục",
        "CD": "build-release.yml + Argo CD",
        "Infra": "Terraform + Ansible · dựng một lần",
    }.get(lane, "")
    return page(
        f"""<div class="main"><div class="flow">{"".join(chips)}</div>
      <div class="card" style="border-left:8px solid {c}"><h3><span style="color:{c}">{head}</span> · {html.escape(n["name"])}</h3>
      {rows_html}</div></div>""",
        lane,
        title,
    )


def html_term(sc: dict, lines: list[str]) -> str:
    def fmt(line: str) -> str:
        e = html.escape(line)
        if line.startswith("$ "):
            return f'<span class="p">{e}</span>'
        if line.startswith("#"):
            return f'<span class="c">{e}</span>'
        if line.startswith(("+++", "---", "@@")):
            return f'<span class="c">{e}</span>'
        if line.startswith("+"):
            return f'<span style="color:#3ecf8e;background:#0f2a1e">{e}</span>'
        if line.startswith("-"):
            return f'<span style="color:#ff7b7b;background:#2d1414">{e}</span>'
        if line.startswith(("E ", ">", "FAILED")):
            return f'<span style="color:#ff7b7b">{e}</span>'
        return re.sub(
            r"(&quot;ready&quot;: ?true|&quot;passed&quot;: true|Successfully built \w+|Login Succeeded|Apply complete!.*|"
            r"failed=0|\d+ passed|&quot;git_sha&quot;: ?&quot;\w+&quot;|Plan: .*|\bSynced\b|\bHealthy\b|PASSED|passed|SUCCESS|created +/mlops/\w+)",
            r'<span class="g">\1</span>',
            e,
        )

    body = "\n".join(fmt(x) for x in lines)
    return page(
        f"""<div class="term"><div class="tb"><i style="background:#ff5f56"></i><i style="background:#ffbd2e"></i>
      <i style="background:#27c93f"></i><span>{html.escape(sc["title"])}</span></div><pre>{body}</pre></div>""",
        sc["lane"],
        sc["title"],
    )


def html_arch() -> str:
    def box(x, y, w, h, title, sub, color):
        return (
            f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="#121821" stroke="{color}" stroke-width="3"/>'
            f'<text x="{x + w / 2}" y="{y + 44}" text-anchor="middle" font-size="30" font-weight="700" fill="#e8eaf0">{title}</text>'
            f'<text x="{x + w / 2}" y="{y + 84}" text-anchor="middle" font-size="21" fill="#9aa4b5">{sub}</text>'
        )

    def arrow(x1, y1, x2, y2, label="", color="#56606f"):
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2 - 12
        return (
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="3" marker-end="url(#a)"/>'
            f'<text x="{mx}" y="{my}" text-anchor="middle" font-size="19" fill="#9aa4b5">{label}</text>'
        )

    svg = f"""<svg width="1792" height="780" viewBox="0 0 1792 780" font-family="DejaVu Sans">
    <defs><marker id="a" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="#56606f"/></marker></defs>
    {box(20, 300, 280, 130, "GitHub (git)", "code · data manifest", "#e8eaf0")}
    {box(420, 60, 330, 130, "CI", "lint · test · image · Trivy", LANES["CI"])}
    {box(420, 300, 330, 130, "CT", "data → train → gate", LANES["CT"])}
    {box(420, 540, 330, 130, "Build & release", "image → Harbor → PR", LANES["CD"])}
    {box(870, 300, 280, 130, "MLflow", "version · alias champion", LANES["CT"])}
    {box(870, 540, 280, 130, "Harbor", "registry + Trivy", LANES["CD"])}
    {box(1270, 540, 240, 130, "Argo CD", "GitOps sync main", LANES["CD"])}
    {box(1270, 220, 500, 210, "k3s (EC2)", "", LANES["Serving"])}
    <text x="1520" y="340" text-anchor="middle" font-size="22" fill="#e8eaf0">API /predict · Prometheus</text>
    <text x="1520" y="376" text-anchor="middle" font-size="22" fill="#e8eaf0">Grafana · Alertmanager · portal</text>
    {arrow(300, 350, 418, 140, "PR")}
    {arrow(300, 365, 418, 365, "manifest")}
    {arrow(300, 380, 418, 590, "release.env")}
    {arrow(750, 365, 868, 365, "register")}
    {arrow(1010, 432, 760, 560, "fetch")}
    {arrow(750, 620, 868, 620, "push")}
    {arrow(1150, 620, 1268, 620, "deploy PR")}
    {arrow(1390, 538, 1390, 434, "sync")}
    <path d="M1520 220 C 1520 20, 700 0, 590 298" fill="none" stroke="{LANES["Monitoring"]}" stroke-width="3"
          stroke-dasharray="10 8" marker-end="url(#a)"/>
    <text x="1080" y="60" text-anchor="middle" font-size="22" fill="{LANES["Monitoring"]}">drift alert → repository_dispatch → CT</text>
    </svg>"""
    return page(f'<div class="main" style="padding-top:30px"><h2>Kiến trúc tổng thể</h2>{svg}</div>', None)


def html_story() -> str:
    steps = [
        ("PR #50 → merge", "+50 ảnh mới vào test set (225 ảnh, có 50 ảnh đêm)", "#9aa4b5"),
        ("CT · rejected", "yolo11n_coco v1: mAP50 0.414 < 0.45", "#ff5d5d"),
        ("CT · retrain (fallback)", "yolo11s_coco v1: mAP50 0.547 · p95 93 ms", "#3ecf8e"),
        ("PR #51 → #52 → live", "release → build → Harbor → deploy → Argo CD", LANES["CD"]),
    ]
    cards = "".join(
        f"""<div class="card" style="flex:1;border-top:8px solid {c};min-height:330px">
        <div class="sub mono" style="font-size:26px">bước {k + 1}</div>
        <h3 style="font-size:40px;margin:14px 0">{html.escape(t)}</h3><div style="font-size:32px;line-height:1.45">{html.escape(d)}</div></div>"""
        for k, (t, d, c) in enumerate(steps)
    )
    return page(
        f"""<div class="main"><h2>Chạy thật hôm nay · 15/12/2026 · nhánh demo/live</h2>
      <div class="sub" style="margin-bottom:40px">Dữ liệu mới → CT từ chối → tự train lại bằng phương án dự phòng → phát hành</div>
      <div style="display:flex;gap:22px">{cards}</div>
      <div class="sub" style="margin-top:56px;font-size:32px">Merge PR #50 → PR release: 4 phút 24 giây, không ai can thiệp.
      Merge PR #50 → API mới live: 13 phút 24 giây, gồm 2 lần người duyệt merge.</div></div>""",
        "CT",
        "Bằng chứng: GitHub Actions · MLflow · Argo CD",
    )


def html_road(sc: dict) -> str:
    """The journey map: every step of the path, the current one lit."""
    at = sc["at"]
    cells = []
    for j, (t, sub, lane, when) in enumerate(sc["steps"]):
        c = LANES[lane]
        on, done = j == at, j < at
        border = c if on or done else "#2f3744"
        bg = c if on else "#121821"
        fg = "#0d1117" if on else "#e8eaf0" if done else "#8d96a8"
        tick = " ✓" if done else ""
        lift = "transform:translateY(-14px);box-shadow:0 16px 40px rgba(0,0,0,.6);" if on else ""
        cells.append(
            f"""<div style="flex:1;border:3px solid {border};background:{bg};color:{fg};border-radius:20px;
            padding:26px 20px;min-height:330px;{lift}">
            <div style="font-size:22px;opacity:.85">bước {j + 1}{tick}</div>
            <div style="font-size:44px;font-weight:700;margin:12px 0 16px;line-height:1.1">{html.escape(t)}</div>
            <div style="font-size:28px;line-height:1.35">{html.escape(sub)}</div>
            <div class="mono" style="font-size:26px;margin-top:18px;opacity:.9">{html.escape(when)}</div></div>"""
        )
        if j < len(sc["steps"]) - 1:
            cells.append('<div style="align-self:center;font-size:44px;color:#56606f">→</div>')
    lane = sc["steps"][min(at, len(sc["steps"]) - 1)][2]
    return page(
        f"""<div class="main"><h1 style="font-size:58px;margin-bottom:14px">{html.escape(sc["title"])}</h1>
      <div class="sub" style="margin-bottom:90px">{html.escape(sc.get("sub", ""))}</div>
      <div style="display:flex;gap:12px;align-items:stretch">{"".join(cells)}</div></div>""",
        lane,
        sc.get("bar", ""),
    )


def html_chain(sc: dict) -> str:
    """A whole pipeline on one slide: node, what it does, where it runs, how long it took."""
    c = LANES[sc["lane"]]
    cards = []
    for j, (name, what, where, took) in enumerate(sc["nodes"]):
        bad = took.startswith("✗")
        col = "#ff5d5d" if bad else c
        cards.append(
            f"""<div style="flex:1;border:2px solid {col};border-top:8px solid {col};border-radius:14px;
            background:#121821;padding:18px 16px;display:flex;flex-direction:column;gap:12px">
            <div style="font-size:19px;color:#9aa4b5">node {j + 1}</div>
            <div style="font-size:29px;font-weight:700;line-height:1.2">{html.escape(name)}</div>
            <div style="font-size:23px;line-height:1.35;color:#c7cdd8;flex:1">{html.escape(what)}</div>
            <div class="mono" style="font-size:19px;color:{c}">{html.escape(where)}</div>
            <div class="mono" style="font-size:24px;font-weight:700;color:{"#ff5d5d" if bad else "#3ecf8e"}">{html.escape(took)}</div></div>"""
        )
        if j < len(sc["nodes"]) - 1:
            cards.append('<div style="align-self:center;font-size:30px;color:#56606f">→</div>')
    return page(
        f"""<div class="main"><h2 style="color:{c}">{html.escape(sc["title"])}</h2>
      <div class="sub" style="margin-bottom:34px">{html.escape(sc.get("sub", ""))}</div>
      <div style="display:flex;gap:8px;align-items:stretch;height:560px">{"".join(cards)}</div></div>""",
        sc["lane"],
        sc.get("bar", ""),
    )


def html_gate(sc: dict) -> str:
    """Gate decisions as bars: each candidate against the thresholds of its module.yaml."""

    def bar(name: str, v: float, vmax: float, line: float, ok: bool, unit: str, note: str) -> str:
        col = "#3ecf8e" if ok else "#ff5d5d"
        return f"""<div style="display:flex;align-items:center;gap:20px;margin:16px 0">
          <div style="width:380px;font-size:26px;font-weight:700;line-height:1.2">{html.escape(name)}</div>
          <div style="flex:1;height:54px;background:#121821;border-radius:10px;position:relative">
            <div style="width:{v / vmax * 100:.1f}%;height:100%;background:{col};border-radius:10px"></div>
            <div style="position:absolute;left:{line / vmax * 100:.1f}%;top:-10px;bottom:-10px;border-left:4px dashed #e8eaf0"></div>
          </div>
          <div class="mono" style="width:150px;font-size:32px;font-weight:700;color:{col}">{v:g}{unit}</div>
          <div style="width:300px;font-size:24px;font-weight:700;color:{col}">{html.escape(note)}</div></div>"""

    body = ""
    for title, rows, vmax, unit in sc["blocks"]:
        body += f'<div style="font-size:28px;color:#9aa4b5;margin:26px 0 6px">{html.escape(title)}</div>'
        body += "".join(bar(n, v, vmax, line, ok, unit, note) for n, v, line, ok, note in rows)
    return page(
        f"""<div class="main"><h2>{html.escape(sc["title"])}</h2>
      <div class="sub" style="margin-bottom:10px">{html.escape(sc["sub"])}</div>{body}</div>""",
        "CT",
        "benchmark → gate",
    )


def html_curve(sc: dict, A: Path) -> str:
    """Training curves from MLflow: per-epoch metrics, and the test result the gate saw."""
    hist = json.loads((A / sc["history"]).read_text())

    def svg(series: list[tuple[str, list[float], str]], title: str, w: int = 820, h: int = 430) -> str:
        allv = [v for _, vs, _ in series for v in vs]
        lo, hi = min(allv) * 0.9, max(allv) * 1.08
        n = max(len(vs) for _, vs, _ in series)
        px = lambda i: 70 + i * (w - 100) / (n - 1)  # noqa: E731
        py = lambda v: h - 50 - (v - lo) / (hi - lo) * (h - 90)  # noqa: E731
        out = [
            f'<text x="70" y="26" font-size="26" fill="#e8eaf0" font-weight="700">{html.escape(title)}</text>'
        ]
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            out.append(f'<line x1="70" x2="{w - 30}" y1="{py(v):.0f}" y2="{py(v):.0f}" stroke="#262c36"/>')
            out.append(
                f'<text x="60" y="{py(v) + 6:.0f}" font-size="18" fill="#7d8696" text-anchor="end">{v:.2f}</text>'
            )
        for i in range(0, n, 2):
            out.append(
                f'<text x="{px(i):.0f}" y="{h - 18}" font-size="18" fill="#7d8696" text-anchor="middle">{i + 1}</text>'
            )
        for j, (name, vs, c) in enumerate(series):
            pts = " ".join(f"{px(i):.0f},{py(v):.0f}" for i, v in enumerate(vs))
            out.append(f'<polyline points="{pts}" fill="none" stroke="{c}" stroke-width="5"/>')
            out.append(f'<circle cx="{px(len(vs) - 1):.0f}" cy="{py(vs[-1]):.0f}" r="8" fill="{c}"/>')
            out.append(
                f'<text x="{w - 30}" y="{60 + j * 30}" font-size="22" fill="{c}" text-anchor="end">{html.escape(name)}</text>'
            )
        return f'<svg width="{w}" height="{h}" font-family="DejaVu Sans">{"".join(out)}</svg>'

    left = svg([(n, hist[k], c) for k, n, c in sc["loss"]], "loss khi train (giảm là đang học)")
    right = svg([(n, hist[k], c) for k, n, c in sc["metric"]], "mAP50 trên tập val sau mỗi epoch")
    r = sc["result"]
    return page(
        f"""<div class="main"><h2>{html.escape(sc["title"])}</h2>
      <div class="sub" style="margin-bottom:24px">{html.escape(sc["sub"])}</div>
      <div style="display:flex;gap:40px">{left}{right}</div>
      <div style="display:flex;gap:26px;align-items:center;margin-top:26px;font-size:32px">
        <span>Benchmark trên {r.get("n", 225)} ảnh test: mAP50 <b class="mono">{r["map50"]}</b> · p95 <b class="mono">{r["p95"]} ms</b></span>
        <span style="padding:10px 26px;border-radius:999px;font-weight:700;background:{"#3ecf8e" if r["verdict"].startswith("PASS") else "#ff5d5d"};color:#0d1117">{html.escape(r["verdict"])}</span></div></div>""",
        "CT",
        "train thật · MLflow",
    )


def html_loop() -> str:
    pts = [
        ("Code / Data", "#e8eaf0"),
        ("CI", LANES["CI"]),
        ("merge main", "#e8eaf0"),
        ("CT + gate", LANES["CT"]),
        ("release PR", "#e8eaf0"),
        ("CD · Argo CD", LANES["CD"]),
        ("Production", LANES["Serving"]),
        ("Prometheus", LANES["Monitoring"]),
        ("drift alert", LANES["Monitoring"]),
    ]
    import math

    cx, cy, rx, ry = 896, 400, 600, 320
    items = []
    for k, (t, c) in enumerate(pts):
        a = -math.pi / 2 + 2 * math.pi * k / len(pts)
        x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
        items.append(
            f'<rect x="{x - 130}" y="{y - 40}" width="260" height="80" rx="40" fill="#121821" stroke="{c}" stroke-width="3"/>'
            f'<text x="{x}" y="{y + 9}" text-anchor="middle" font-size="25" font-weight="700" fill="{c}">{t}</text>'
        )
    svg = f"""<svg width="1792" height="800" font-family="DejaVu Sans">
      <ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="none" stroke="#2f3744" stroke-width="4" stroke-dasharray="14 10"/>
      {"".join(items)}
      <text x="{cx}" y="{cy - 10}" text-anchor="middle" font-size="40" font-weight="700" fill="#e8eaf0">vòng lặp MLOps</text>
      <text x="{cx}" y="{cy + 34}" text-anchor="middle" font-size="24" fill="#9aa4b5">mọi bước để lại dấu vết trong git</text></svg>"""
    return page(
        f'<div class="main" style="padding-top:20px">{svg}</div>', "Monitoring", "drift → CT → gate → CD"
    )


def html_credits(sc: dict) -> str:
    rows = [
        ("Mã nguồn", "github.com/Chinhvn113/mlops-vehicle · issue #48 · PR #49"),
        (
            "Video giao thông",
            "“4K Road traffic video for object detection and tracking” — StraMS, YouTube "
            "(youtube.com/watch?v=QuUxHIVUoaY), " + sc.get("span", "đoạn 18:30–19:35"),
        ),
        ("Model", "YOLO11 (Ultralytics, AGPL-3.0), trọng số COCO-pretrained"),
        ("Dữ liệu", "COCO 2017: ảnh Flickr theo giấy phép riêng, annotation CC BY 4.0"),
        (
            "Công cụ",
            "GitHub Actions · MLflow · Harbor · Trivy · Argo CD · k3s · Prometheus · Terraform · Ansible",
        ),
    ]
    body = "".join(f'<div class="row"><b>{k}</b><div>{html.escape(v)}</div></div>' for k, v in rows)
    return page(f'<div class="main"><h2>Nguồn & ghi công</h2><div class="card">{body}</div></div>')


# ---------------------------------------------------------------- frame scenes (PIL)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_B if bold else FONT, size)


def hexrgb(c: str) -> tuple[int, int, int]:
    return tuple(int(c[i : i + 2], 16) for i in (1, 3, 5))


def read_frames(clip: str, start: float, seconds: float, w: int, h: int):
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
        f"fps={FPS},scale={w}:{h}",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as p:
        while chunk := p.stdout.read(w * h * 3):
            yield Image.fromarray(np.frombuffer(chunk, np.uint8).reshape(h, w, 3))


def draw_boxes(im: Image.Image, dets: list[dict], scale: float, thr: float = 0.3, lw: int = 4) -> int:
    d = ImageDraw.Draw(im)
    f = font(max(14, int(22 * scale / 1.5)), True)
    n = 0
    for det in dets:
        if det["confidence"] < thr:
            continue
        n += 1
        x1, y1, x2, y2 = (v * scale for v in det["bbox"])
        c = hexrgb(CLASS_COLORS.get(det["label"], "#ffb000"))
        d.rectangle([x1, y1, x2, y2], outline=c, width=lw)
        t = f"{det['label']} {det['confidence'] * 100:.0f}"
        tw = d.textlength(t, font=f) + 10
        th = f.size + 8
        ty = y1 - th if y1 - th > 0 else y1
        d.rectangle([x1, ty, x1 + tw, ty + th], fill=c)
        d.text((x1 + 5, ty + 3), t, font=f, fill=(15, 15, 15))
    return n


def chip(d: ImageDraw.ImageDraw, x: int, y: int, text: str, color: str) -> None:
    f = font(22, True)
    w = d.textlength(text, font=f) + 32
    d.rounded_rectangle([x, y, x + w, y + 38], radius=19, fill=hexrgb(color))
    d.text((x + 16, y + 6), text, font=f, fill=(13, 17, 23))


def clip_frames(sc: dict, clip: str, det: dict):
    scale = W / det["size"][0]
    frames = det["frames"]
    for k, im in enumerate(read_frames(clip, sc["start"], sc["seconds"], W, H)):
        idx = round((sc["start"] - det["start"]) * det["fps"] + k * det["fps"] / FPS)
        r = frames[min(idx, len(frames) - 1)]
        n = draw_boxes(im, r["detections"], scale)
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle([36, 36, 560, 290], radius=16, fill=(10, 12, 16, 200))
        chip(d, 56, 54, "Serving", LANES["Serving"])
        d.text((56, 108), f"{r['module']} v{r['model_version']}", font=font(26, True), fill="white")
        d.text((56, 146), f"Xe trong khung: {n}", font=font(30, True), fill=hexrgb(LANES["Serving"]))
        counts = {}
        for x in r["detections"]:
            if x["confidence"] >= 0.3:
                counts[x["label"]] = counts.get(x["label"], 0) + 1
        d.text(
            (56, 192),
            "  ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "—",
            font=font(24),
            fill="white",
        )
        d.text(
            (56, 234),
            f"model latency {r['latency_ms']:.0f} ms · POST /predict",
            font=font(22),
            fill=(170, 178, 190),
        )
        d.text(
            (W - 36, 40),
            "Nguồn: StraMS · 4K Road traffic video (YouTube)",
            font=font(20),
            fill=(220, 220, 220),
            anchor="ra",
        )
        yield im


def image_stats(im: Image.Image) -> tuple[float, float]:  # same as app/main.py
    g = np.asarray(im.convert("L").resize((128, 128)), dtype=np.float32)
    return float(g.mean() / 255), float(
        (np.abs(np.diff(g, axis=0)).mean() + np.abs(np.diff(g, axis=1)).mean()) / 2
    )


def drift_frames(dets: dict, clip: str, seconds: float):
    modes = [
        ("normal", "Bình thường", "#3ecf8e"),
        ("dark", "Ban đêm · độ sáng ×0.15", LANES["Monitoring"]),
        ("blur", "Mờ · Gaussian r=8", LANES["CI"]),
    ]
    pw, ph = 600, 540
    road = (240, 0, 1040, 720)  # centre of the 1280x720 frame: the carriageway
    src = list(read_frames(clip, dets["normal"]["start"], 12.05, 1280, 720))
    nsrc = min(len(src), *(len(dets[m]["frames"]) for m, _, _ in modes))
    total = int(seconds * FPS)
    means = {
        m: np.mean([sum(x["confidence"] >= 0.3 for x in f["detections"]) for f in dets[m]["frames"]])
        for m, _, _ in modes
    }
    for k in range(total):
        idx = min(nsrc - 1, int(k * nsrc / total))  # slow motion over the whole scene
        canvas = Image.new("RGB", (W, H), (13, 17, 23))
        d = ImageDraw.Draw(canvas)
        d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
        chip(d, 48, 16, "Monitoring", LANES["Monitoring"])
        d.text((220, 20), "Cùng một đoạn video, ba điều kiện đầu vào", font=font(24), fill=(154, 164, 181))
        for j, (m, label, color) in enumerate(modes):
            x0, y0 = 48 + j * (pw + 36), 150
            base = src[idx]
            im = (
                ImageEnhance.Brightness(base).enhance(0.15)
                if m == "dark"
                else base.filter(ImageFilter.GaussianBlur(8))
                if m == "blur"
                else base.copy()
            )
            bright, sharp = image_stats(im)
            r = dets[m]["frames"][idx]
            n = draw_boxes(im, r["detections"], 1.0, lw=5)
            canvas.paste(im.crop(road).resize((pw, ph)), (x0, y0))
            d.rectangle([x0, y0, x0 + pw, y0 + ph], outline=hexrgb(color), width=4)
            d.text((x0, y0 - 50), label, font=font(30, True), fill=hexrgb(color))
            y = y0 + ph + 20
            d.text((x0, y), f"xe trong frame: {n}", font=font(30, True), fill="white")
            d.text(
                (x0, y + 44), f"trung bình 12 s: {means[m]:.2f} xe/frame", font=font(25), fill=(200, 205, 215)
            )
            bc = (255, 93, 93) if bright < 0.25 else (200, 205, 215)
            sc_ = (255, 93, 93) if sharp < 3 else (200, 205, 215)
            d.text((x0, y + 84), f"độ sáng {bright:.2f}", font=font(25), fill=bc)
            d.text((x0 + 250, y + 84), f"độ nét {sharp:.1f}", font=font(25), fill=sc_)
        d.text(
            (48, 872),
            "Ngưỡng alert: độ sáng < 0.25 (InputDriftDark) · độ nét < 3 (InputDriftBlurry) · giữ 2 phút, ≥ 30 ảnh / 10 phút",
            font=font(24),
            fill=(154, 164, 181),
        )
        yield canvas


DARKEN = {"normal": lambda im: im, "dark": lambda im: ImageEnhance.Brightness(im).enhance(0.15)}


def versus_frames(sc: dict, clip: str, dets: dict, seconds: float):
    """The same seconds of the test video through two models (or two conditions), side by side, real time."""
    panels = sc["panels"]
    pw = 900 if len(panels) == 2 else 1300
    ph = round(pw * 9 / 16)
    gap = (W - pw * len(panels)) // (len(panels) + 1)
    y0 = 150
    means = {
        p["det"]: np.mean(
            [sum(x["confidence"] >= 0.3 for x in f["detections"]) for f in dets[p["det"]]["frames"]]
        )
        for p in panels
    }
    first = dets[panels[0]["det"]]
    for k, base in enumerate(read_frames(clip, sc.get("start", first["start"]), seconds, 1280, 720)):
        idx = round(
            (sc.get("start", first["start"]) - first["start"]) * first["fps"] + k * first["fps"] / FPS
        )
        canvas = Image.new("RGB", (W, H), (13, 17, 23))
        d = ImageDraw.Draw(canvas)
        d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
        chip(d, 48, 16, sc["lane"], LANES[sc["lane"]])
        d.text((220, 20), sc["title"], font=font(24), fill=(154, 164, 181))
        d.text(
            (W - 48, 22),
            "Nguồn: StraMS · 4K Road traffic video (YouTube)",
            font=font(20),
            fill=(154, 164, 181),
            anchor="ra",
        )
        for j, p in enumerate(panels):
            x0 = gap + j * (pw + gap)
            fr = dets[p["det"]]["frames"]
            r = fr[min(idx, len(fr) - 1)]
            im = DARKEN[p["mode"]](base.copy())
            n = draw_boxes(im, r["detections"], 1.0, lw=4)
            canvas.paste(im.resize((pw, ph)), (x0, y0))
            col = hexrgb(p["color"])
            d.rectangle([x0 - 3, y0 - 3, x0 + pw + 3, y0 + ph + 3], outline=col, width=5)
            d.text((x0, y0 - 52), p["label"], font=font(30, True), fill=col)
            y = y0 + ph + 22
            d.text((x0, y), f"xe trong frame: {n}", font=font(34, True), fill="white")
            d.text((x0 + 420, y + 6), f"trung bình: {means[p['det']]:.2f} xe/frame", font=font(27), fill=col)
            d.text((x0, y + 54), p.get("sub", ""), font=font(24), fill=(170, 178, 190))
        yield canvas


def testset_png(sc: dict, A: Path, out: Path) -> Path:
    """The labelled test set, one block per batch; the batch that arrived in the PR is outlined."""
    man = json.loads((A / sc["manifest"]).read_text())
    imgs = A / sc["images"]
    groups: dict[str, list] = {}
    for e in man["images"]:
        if e["split"] == "test":
            groups.setdefault(e["batch"], []).append(e)
    canvas = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
    chip(d, 48, 16, sc["lane"], LANES[sc["lane"]])
    d.text((220, 20), sc["title"], font=font(24), fill=(154, 164, 181))
    cols, tw, th = 5, 84, 60
    bw = cols * (tw + 4) + 24
    order = sc["batches"]
    x = (W - len(order) * bw - (len(order) - 1) * 24) // 2
    for name, label, color in order:
        es = groups.get(name, [])
        col = hexrgb(color)
        d.text((x, 110), label, font=font(26, True), fill=col)
        d.text(
            (x, 146),
            f"{len(es)} ảnh · {sum(len(e['labels']) for e in es)} xe có nhãn",
            font=font(22),
            fill=(200, 205, 215),
        )
        d.rounded_rectangle(
            [x - 6, 186, x + bw - 18, 186 + 10 * (th + 4) + 20], radius=12, outline=col, width=3
        )
        for k, e in enumerate(es[: cols * 10]):
            im = Image.open(imgs / e["file"]).convert("RGB")
            im = (
                im.crop(
                    (
                        (im.width - im.height * tw // th) // 2,
                        0,
                        (im.width + im.height * tw // th) // 2,
                        im.height,
                    )
                )
                if im.width * th > im.height * tw
                else im
            )
            canvas.paste(im.resize((tw, th)), (x + 4 + (k % cols) * (tw + 4), 196 + (k // cols) * (th + 4)))
        x += bw + 24
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return out


def evalgrid_png(sc: dict, A: Path, out: Path) -> Path:
    """Evaluate, made visible: test images with the true labels and what each model found."""
    rows = {r["file"]: r for r in json.loads((A / sc["preds"]).read_text())}
    canvas = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
    chip(d, 48, 16, sc["lane"], LANES[sc["lane"]])
    d.text((220, 20), sc["title"], font=font(24), fill=(154, 164, 181))
    cw, chh = 540, 350
    heads = [("Nhãn thật", "#e8eaf0"), (sc["models"][0], "#ff5d5d"), (sc["models"][1], "#3ecf8e")]
    x0 = 250
    for j, (t, c) in enumerate(heads):
        d.text((x0 + j * (cw + 20) + cw // 2, 96), t, font=font(28, True), fill=hexrgb(c), anchor="ma")
    for i, (f, label) in enumerate(sc["rows"]):
        r = rows[f]
        y = 140 + i * (chh + 40)
        d.text((40, y + chh // 2 - 30), label, font=font(26, True), fill=(232, 234, 240))
        src = Image.open(A / sc["images"] / f).convert("RGB")
        k = min(cw / src.width, chh / src.height)
        for j in range(3):
            im = src.copy()
            if j == 0:
                dd = ImageDraw.Draw(im)
                for g in r["gt"]:
                    dd.rectangle(g["bbox"], outline=(255, 255, 255), width=3)
                note = f"{len(r['gt'])} xe"
            else:
                key = "n" if j == 1 else "s"
                draw_boxes(im, r[key]["dets"], 1.0, lw=3)
                note = f"tìm đúng {r[key]['hit']}/{len(r['gt'])} xe"
            im = im.resize((round(src.width * k), round(src.height * k)))
            x = x0 + j * (cw + 20) + (cw - im.width) // 2
            canvas.paste(im, (x, y))
            d.text(
                (x0 + j * (cw + 20) + cw // 2, y + chh + 4),
                note,
                font=font(24, True),
                fill=hexrgb(heads[j][1]),
                anchor="ma",
            )
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return out


SPLIT_COLORS = {"train": "#4cc9f0", "val": "#9aa4b5", "test": "#ffb000"}


def _mmss(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def extract_frames(sc: dict, A: Path, seconds: float):
    """How the dataset is cut out of the camera video: timeline, playhead, frames going to train/val/test."""
    import cv2

    man = json.loads((A / sc["manifest"]).read_text())
    imgs = A / sc["images"]
    dur = float(sc["duration"])
    cuts = sorted((e["t"], e["split"], e["file"]) for e in man["images"] if e["variant"] == "normal")
    nights = {e["source_frame"] for e in man["images"] if e["variant"] == "night"}
    by_t = {e["t"]: e["source_frame"] for e in man["images"] if e["variant"] == "normal"}
    # video time per output frame: slow down around the test stretch
    knots = [(0.0, 0.0), (0.38, 1080.0), (0.70, 1200.0), (1.0, dur)]

    def vt(p: float) -> float:
        for (p0, t0), (p1, t1) in zip(knots, knots[1:], strict=False):
            if p <= p1:
                return t0 + (p - p0) / (p1 - p0) * (t1 - t0)
        return dur

    x0, x1, by = 80, W - 80, 112
    sx = lambda t: x0 + t / dur * (x1 - x0)  # noqa: E731
    base = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(base)
    d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
    chip(d, 48, 16, "CT", LANES["CT"])
    d.text((150, 20), sc["title"], font=font(24), fill=(154, 164, 181))
    d.rounded_rectangle([x0, by, x1, by + 34], radius=8, fill=(30, 36, 46))
    for split, cfg in man["plan"].items():
        for a, b in cfg["ranges"]:
            d.rectangle([sx(a), by, sx(min(b, dur)), by + 34], fill=hexrgb(SPLIT_COLORS[split]))
    for t in range(0, int(dur) + 1, 300):
        d.text((sx(t), by + 42), _mmss(t), font=font(18), fill=(141, 150, 168), anchor="ma")
    d.text(
        (sx(1142), by - 8),
        "đoạn video test · 18:30–19:35",
        font=font(20, True),
        fill=hexrgb(SPLIT_COLORS["test"]),
        anchor="md",
    )
    lx = x0
    for split, label in (("train", "train"), ("val", "val"), ("test", "test (không bao giờ train)")):
        d.rectangle([lx, by + 74, lx + 22, by + 96], fill=hexrgb(SPLIT_COLORS[split]))
        d.text((lx + 32, by + 72), label, font=font(22), fill=(220, 224, 232))
        lx += 70 + d.textlength(label, font=font(22))
    d.text(
        (x1, by + 72),
        "bỏ trống 30 s hai bên đoạn test để không lẫn frame gần giống",
        font=font(22),
        fill=(141, 150, 168),
        anchor="ra",
    )

    cap = cv2.VideoCapture(str(sc["video"]))
    vw, vh = 1080, 608
    thumbs: dict[str, Image.Image] = {}
    total = int(seconds * FPS)
    for k in range(total):
        p = min(1.0, max(0.0, (k / FPS - 0.6) / max(0.1, seconds - 2.0)))
        t = vt(p)
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
        ok, fr = cap.read()
        frame = base.copy()
        fd = ImageDraw.Draw(frame)
        fd.rectangle([sx(t) - 2, by - 6, sx(t) + 2, by + 40], fill=(255, 255, 255))
        vy = 250
        if ok:
            im = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).resize((vw, vh))
            frame.paste(im, (80, vy))
        done = [c for c in cuts if c[0] <= t]
        cur = done[-1] if done and t - done[-1][0] < 1.2 * (1.0 if t > 1100 else 3.0) else None
        col = hexrgb(SPLIT_COLORS[cur[1]]) if cur else (60, 66, 78)
        fd.rectangle([77, vy - 3, 80 + vw + 3, vy + vh + 3], outline=col, width=5)
        fd.text((80, vy + vh + 14), f"video {_mmss(t)} / {_mmss(dur)}", font=font(26, True), fill="white")
        if cur:
            fd.text(
                (80 + vw, vy + vh + 14),
                f"cắt frame t={cur[0]:.0f}s → {cur[1]}",
                font=font(26, True),
                fill=col,
                anchor="ra",
            )
        # counters + the last frames cut
        px = 80 + vw + 40
        counts = {s: sum(c[1] == s for c in done) for s in SPLIT_COLORS}
        fd.text((px, vy - 2), "frame đã cắt", font=font(24, True), fill=(220, 224, 232))
        cy = vy + 36
        for split in SPLIT_COLORS:
            fd.text(
                (px, cy),
                f"{split:5s} {counts[split]:4d}",
                font=font(26, True),
                fill=hexrgb(SPLIT_COLORS[split]),
            )
            cy += 36
        gy, tw, th = cy + 16, 200, 112
        for j, (tt, split, _f) in enumerate(reversed(done[-8:])):
            src = by_t[tt]
            if src not in thumbs:
                with Image.open(imgs / split / src) as im:
                    thumbs[src] = im.convert("RGB").resize((tw, th))
            gx, gyy = px + (j % 3) * (tw + 10), gy + (j // 3) * (th + 34)
            frame.paste(thumbs[src], (gx, gyy))
            fd.rectangle(
                [gx - 2, gyy - 2, gx + tw + 2, gyy + th + 2], outline=hexrgb(SPLIT_COLORS[split]), width=3
            )
            fd.text(
                (gx, gyy + th + 4),
                f"{_mmss(tt)} {split}" + (" +đêm" if src in nights else ""),
                font=font(18),
                fill=(200, 205, 215),
            )
        yield frame
    cap.release()


def teacher_png(sc: dict, A: Path, out: Path) -> Path:
    """Labelling: the teacher's boxes on a frame, the darkened copy that keeps them, the label file."""
    man = json.loads((A / sc["manifest"]).read_text())
    e = next(x for x in man["images"] if x["file"] == sc["file"])
    night = next(
        (x for x in man["images"] if x["source_frame"] == e["source_frame"] and x["variant"] == "night"), None
    )
    names = man["classes"]
    canvas = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
    chip(d, 48, 16, "CT", LANES["CT"])
    d.text((150, 20), sc["title"], font=font(24), fill=(154, 164, 181))
    pw, ph = 600, 338

    def boxes(im: Image.Image, color=None) -> Image.Image:
        dd = ImageDraw.Draw(im)
        for c, cx, cy, w, h in e["labels"]:
            x1, y1 = (cx - w / 2) * im.width, (cy - h / 2) * im.height
            x2, y2 = (cx + w / 2) * im.width, (cy + h / 2) * im.height
            col = hexrgb(color or CLASS_COLORS.get(names[int(c)], "#ffb000"))
            dd.rectangle([x1 - 3, y1 - 3, x2 + 3, y2 + 3], outline=col, width=7)
            dd.text((x1, max(0, y1 - 44)), names[int(c)], font=font(38, True), fill=col)
        return im

    with Image.open(A / sc["images"] / e["split"] / e["file"]) as im:
        raw = im.convert("RGB")
    panels = [("1 · frame gốc", raw.copy()), (f"2 · {sc['teacher']} gán nhãn", boxes(raw.copy()))]
    if night:
        with Image.open(A / sc["images"] / night["split"] / night["file"]) as im:
            panels.append(("3 · bản đêm, giữ nguyên nhãn", boxes(im.convert("RGB"), "#ff7eb6")))
    for j, (t, im) in enumerate(panels):
        x = 40 + j * (pw + 30)
        d.text((x, 100), t, font=font(28, True), fill=(232, 234, 240))
        canvas.paste(im.resize((pw, ph)), (x, 146))
    stem = e["file"].replace(".jpg", "")
    lines = [f"labels/{e['split']}/{stem}.txt   # lớp  cx  cy  w  h (chuẩn hoá 0–1)"] + [
        f"{int(c)} {cx:.4f} {cy:.4f} {w:.4f} {h:.4f}    # {names[int(c)]}"
        for c, cx, cy, w, h in e["labels"][:6]
    ]
    y = 510
    d.rounded_rectangle([40, y - 14, W - 40, y + 32 * len(lines) + 14], radius=12, fill=(10, 12, 16))
    for i, line in enumerate(lines):
        d.text(
            (64, y + i * 32),
            line,
            font=ImageFont.truetype(FONT.replace("DejaVuSans", "DejaVuSansMono"), 22),
            fill=(125, 134, 150) if i == 0 else (201, 209, 217),
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return out


def termlapse_frames(sc: dict, A: Path, seconds: float):
    """A recorded terminal (rec_log snapshots) played back fast, with the real clock."""
    import time as _time

    snaps = json.loads((A / sc["src"]).read_text())
    keep = re.compile(sc["keep"]) if sc.get("keep") else None
    t0, t1 = snaps[0]["t"], snaps[-1]["t"]
    hold0, hold1 = 0.8, 2.2
    speed = (t1 - t0) / max(0.1, seconds - hold0 - hold1)
    mono = ImageFont.truetype(FONT.replace("DejaVuSans", "DejaVuSansMono"), 21)
    base = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(base)
    d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
    chip(d, 48, 16, sc["lane"], LANES[sc["lane"]])
    d.text((220, 22), sc["title"], font=font(22), fill=(154, 164, 181))
    d.rounded_rectangle([90, 100, W - 90, CONTENT_H - 10], radius=14, fill=(10, 12, 16), outline=(47, 55, 68))
    d.rectangle([91, 101, W - 91, 140], fill=(22, 27, 34))
    for j, c in enumerate(("#ff5f56", "#ffbd2e", "#27c93f")):
        d.ellipse([110 + j * 22, 114, 123 + j * 22, 127], fill=hexrgb(c))
    d.text((190, 110), sc.get("host", "máy operator"), font=font(18), fill=(154, 164, 181))
    good = re.compile(sc.get("good", r"passed|PASS|✓"))
    bad = re.compile(sc.get("bad", r"rejected|REJECT|not above|< min"))
    idx = 0
    for n in range(int(seconds * FPS)):
        t = n / FPS
        p = min(1.0, max(0.0, (t - hold0) / max(0.1, seconds - hold0 - hold1)))
        real = t0 + p * (t1 - t0)
        while idx + 1 < len(snaps) and snaps[idx + 1]["t"] <= real:
            idx += 1
        lines = []
        for x in snaps[idx]["lines"]:
            parts = re.split(r"\s{4,}(?=\d+/\d+\s)", x)  # progress redrawn in place: keep the last state
            x = ("      " + parts[-1]) if len(parts) > 1 else x
            if keep and not keep.search(x):
                continue
            if lines and x[:28] == lines[-1][:28] and re.search(r"\d+%|\d+/\d+", x):
                lines[-1] = x  # same progress line again
            else:
                lines.append(x)
        lines = [x[:132] + "…" if len(x) > 133 else x for x in lines][-24:]
        frame = base.copy()
        fd = ImageDraw.Draw(frame)
        for i, line in enumerate(lines):
            col = (201, 209, 217)
            if line.startswith("$ "):
                col = (62, 207, 142)
            elif line.lstrip().startswith("#"):
                col = (125, 134, 150)
            elif bad.search(line):
                col = (255, 123, 123)
            elif good.search(line):
                col = (62, 207, 142)
            fd.text((112, 156 + i * 31), line, font=mono, fill=col)
        clock = _time.strftime("%H:%M:%S", _time.localtime(real))
        label = f"giờ thật {clock}" + (f"  ·  tua ×{speed:.0f}" if 0 < p < 1 and speed > 1.5 else "")
        fd.rounded_rectangle(
            [W - 500, 14, W - 48, 56], radius=21, fill=(40, 30, 10) if 0 < p < 1 else (28, 33, 41)
        )
        fd.text((W - 478, 22), label, font=font(22, True), fill=(255, 176, 0))
        yield frame


def pan_frames(png: Path, sc: dict, seconds: float):
    shot = Image.open(png).convert("RGB")
    if sc.get("box"):
        x0, y0, x1, y1 = sc["box"]
        shot = shot.crop((x0, y0, min(x1, shot.width), min(y1, shot.height)))
    area = CONTENT_H - 70 - 24
    k = min(1840 / shot.width, 1.5)
    cw = round(shot.width * k)
    shot = shot.resize((cw, round(shot.height * k)), Image.LANCZOS)
    base = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(base)
    d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
    chip(d, 48, 16, sc["lane"], LANES[sc["lane"]])
    d.rounded_rectangle([220, 14, W - 48, 56], radius=21, fill=(28, 33, 41))
    d.text((244, 22), sc["url"], font=font(22), fill=(200, 205, 215))
    travel = max(0, shot.height - area)
    total = int(seconds * FPS)
    for k in range(total):
        t = k / FPS
        p = min(1.0, max(0.0, (t - 1.2) / max(0.1, seconds - 2.4)))
        p = p * p * (3 - 2 * p)  # ease
        y = int(travel * p)
        frame = base.copy()
        view = shot.crop((0, y, cw, y + min(area, shot.height)))
        frame.paste(view, ((W - cw) // 2, 70 + 12 + max(0, (area - view.height) // 2)))
        yield frame


FLOW_TAGS = {"CI": "#4cc9f0", "Jenkins": "#ff7eb6", "CT": "#b388ff", "CD": "#3ecf8e"}


def flow_tags(im: Image.Image) -> dict[str, int]:
    """Top y of each section badge on the /flow page: a filled pill of the lane colour in the left gutter."""
    import numpy as np

    strip = np.asarray(im.crop((30, 0, 130, im.height)), dtype=np.int16)
    found: dict[str, int] = {}
    for name, c in FLOW_TAGS.items():
        hit = (np.abs(strip - np.array(hexrgb(c))).sum(axis=2) < 60).sum(axis=1) >= 20
        run = 0
        for y, h in enumerate(hit):
            run = run + 1 if h else 0
            if run == 10:
                found[name] = y - 9
                break
    return found


def flow_crop(im: Image.Image, sc: dict) -> Image.Image:
    if sc.get("section"):
        tags = flow_tags(im)
        first, last = sc["section"]  # crop from the first section's badge to the badge after the last
        order = sorted(tags.items(), key=lambda kv: kv[1])
        if first in tags:
            y0 = tags[first] - 24
            after = [y for n, y in order if y > tags.get(last, tags[first])]
            y1 = after[0] - 24 if after else im.height
            if sc.get("height"):  # fixed size: the picture keeps its scale while the page grows
                y1 = y0 + sc["height"]
            w = sc.get("width", im.width)
            out = Image.new("RGB", (w, y1 - max(0, y0)), (13, 17, 23))
            out.paste(im.crop((0, max(0, y0), min(w, im.width), min(y1, im.height))), (0, 0))
            if sc.get("split"):  # a long chain: cut at a card edge and stack the two halves
                x = sc["split"]
                two = Image.new("RGB", (max(x, w - x), out.height * 2), (13, 17, 23))
                two.paste(out.crop((0, 0, x, out.height)), (0, 0))
                two.paste(out.crop((x, 0, w, out.height)), (0, out.height))
                return two
            return out
    if sc.get("box"):
        x0, y0, x1, y1 = sc["box"]
        return im.crop((x0, y0, min(x1, im.width), min(y1, im.height)))
    return im


def timelapse_frames(dirp: Path, sc: dict, seconds: float):
    """Screenshots from timelapse.py played back fast, with the real clock and the speed-up."""
    import bisect
    import time as _time

    times = json.loads((dirp / "times.json").read_text())
    i0, i1 = sc.get("range", (0, len(times)))
    i1 = min(i1, len(times))
    t0, t1 = times[i0], times[i1 - 1]
    hold0, hold1 = 1.0, 1.8
    speed = (t1 - t0) / max(0.1, seconds - hold0 - hold1)
    area_w, area_h = W - 80, CONTENT_H - 70 - 20
    base = Image.new("RGB", (W, H), (13, 17, 23))
    d = ImageDraw.Draw(base)
    d.rectangle([0, 0, W, 70], fill=(15, 20, 27))
    chip(d, 48, 16, sc["lane"], LANES[sc["lane"]])
    d.rounded_rectangle([220, 14, W - 520, 56], radius=21, fill=(28, 33, 41))
    d.text((244, 22), sc["url"], font=font(22), fill=(200, 205, 215))
    cache: dict[int, Image.Image] = {}

    def shot(idx: int) -> Image.Image:
        if idx not in cache:
            cache.clear()
            for back in range(idx, -1, -1):  # a frame cut off mid-write: show the one before
                try:
                    raw = Image.open(dirp / f"f{back + 1:05d}.jpg").convert("RGB")
                    break
                except OSError:
                    continue
            im = flow_crop(raw, sc)
            k = min(area_w / im.width, area_h / im.height)
            cache[idx] = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        return cache[idx]

    for n in range(int(seconds * FPS)):
        t = n / FPS
        p = min(1.0, max(0.0, (t - hold0) / max(0.1, seconds - hold0 - hold1)))
        real = t0 + p * (t1 - t0)
        idx = max(i0, min(i1 - 1, bisect.bisect_right(times, real) - 1))
        im = shot(idx)
        frame = base.copy()
        frame.paste(im, ((W - im.width) // 2, 70 + 10 + (area_h - im.height) // 2))
        fd = ImageDraw.Draw(frame)
        clock = _time.strftime("%H:%M:%S", _time.localtime(real))
        label = f"giờ thật {clock}" + (f"  ·  tua ×{speed:.0f}" if 0 < p < 1 and speed > 1.5 else "")
        fd.rounded_rectangle(
            [W - 500, 14, W - 48, 56], radius=21, fill=(40, 30, 10) if 0 < p < 1 else (28, 33, 41)
        )
        fd.text((W - 478, 22), label, font=font(22, True), fill=(255, 176, 0))
        yield frame


# ---------------------------------------------------------------- encoding


def encode_frames(frames, out: Path, seconds: float | None = None) -> None:
    cmd = [
        "ffmpeg",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(FPS),
        "-i",
        "-",
        *X264,
        "-an",
        str(out),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as p:
        for n, im in enumerate(frames, 1):
            p.stdin.write(im.convert("RGB").tobytes())
            if seconds and n >= seconds * FPS:
                break
        p.stdin.close()


def encode_still(png: Path, out: Path, seconds: float) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-loop",
            "1",
            "-t",
            f"{seconds:.3f}",
            "-i",
            str(png),
            "-vf",
            f"scale={W}:{H},fade=t=in:st=0:d=0.35",
            *X264,
            "-an",
            str(out),
        ],
        check=True,
    )


def encode_ui(webm: Path, out: Path, start: float, seconds: float) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            str(start),
            "-t",
            f"{seconds:.3f}",
            "-i",
            str(webm),
            "-vf",
            f"scale={W}:{H}:flags=lanczos,fps={FPS}",
            *X264,
            "-an",
            str(out),
        ],
        check=True,
    )


def ts(t: float, sep: str) -> str:
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return (
        f"{h}:{m:02d}:{s:05.2f}"
        if sep == "."
        else f"{h:02d}:{m:02d}:{int(s):02d},{int(round((s % 1) * 1000)):03d}"
    )


ASS_HEAD = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,DejaVu Sans,38,&H00FFFFFF,&H00FFFFFF,&H64000000,&H64000000,0,0,0,0,100,100,0,0,3,14,0,2,150,150,34,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


# the wavs already end in ~0.35 s of silence; SCENE_BEAT is a short breath before the next scene and
# FIXED_BEAT the most a moving scene (timelapse, versus...) may run past its narration
VOICE_LEAD, VOICE_TAIL, SCENE_BEAT, FIXED_BEAT, SR_AUDIO = 0.12, 0.05, 0.3, 1.0, 48000


def add_audio(a: argparse.Namespace, voice: dict, events: list, total: float, work: Path) -> None:
    """Narration (each caption's wav at its caption's start) + soft music ducked under it, muxed into a.out."""
    track = np.zeros(int((total + 1) * SR_AUDIO), np.float32)
    tempo = f"atempo={a.voice_tempo}," if a.voice_tempo != 1.0 else ""
    speed = f"atempo={a.speed}," if a.speed != 1.0 else ""
    for start, _end, cap in events:
        raw = subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-i",
                str(a.voice / voice[cap]["wav"]),
                "-af",
                f"{tempo}aresample={SR_AUDIO}",
                "-ac",
                "1",
                "-f",
                "f32le",
                "-",
            ],
            capture_output=True,
            check=True,
        ).stdout
        x = np.frombuffer(raw, np.float32)
        at = int((start + VOICE_LEAD) * SR_AUDIO)
        track[at : at + len(x)] += x[: len(track) - at]
    narr = work / "narration.wav"
    with wave.open(str(narr), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR_AUDIO)
        w.writeframes((np.clip(track, -1, 1) * 32767).astype("<i2").tobytes())
    inputs = ["-i", str(a.out), "-i", str(narr)]
    if a.music > 0:
        from music import write as write_music

        inputs += ["-i", str(write_music(work / "music.wav", total + 1))]
        mix = (
            f"[2:a]volume={a.music}[m];[1:a]asplit=2[v][key];"
            "[m][key]sidechaincompress=threshold=0.02:ratio=5:attack=120:release=900[md];"
            "[v]pan=stereo|c0=c0|c1=c0[vs];[vs][md]amix=inputs=2:normalize=0,"
        )
    else:
        mix = "[1:a]pan=stereo|c0=c0|c1=c0,"
    tmp = a.out.with_suffix(".audio.mp4")
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            *inputs,
            "-filter_complex",
            mix + f"{speed}loudnorm=I=-16:TP=-1.5:LRA=11,aresample={SR_AUDIO}[a]",
            "-map",
            "0:v",
            "-map",
            "[a]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-t",
            f"{total / a.speed:.3f}",
            "-movflags",
            "+faststart",
            str(tmp),
        ],
        check=True,
    )
    tmp.replace(a.out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", required=True, type=Path)
    ap.add_argument("--clip", required=True)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--chromium")
    ap.add_argument("--only", help="comma-separated scene indexes (preview)")
    ap.add_argument("--crf", default="27")
    ap.add_argument("--reuse", action="store_true", help="keep scene segments already in DIR/build")
    ap.add_argument(
        "--story", default="storyboard", help="storyboard module: storyboard (source 1) or story_flow"
    )
    ap.add_argument("--voice", type=Path, help="voice-over dir from voice.py (index.json + wavs)")
    ap.add_argument("--voice-tempo", type=float, default=1.0, help="speed up the voice (pitch kept)")
    ap.add_argument("--music", type=float, default=0.3, help="music level under the voice, 0 = none")
    ap.add_argument("--speed", type=float, default=1.0, help="play the finished video faster (pitch kept)")
    a = ap.parse_args()
    import importlib

    story_scenes = importlib.import_module(a.story).scenes
    A = a.assets
    work = A / "build"
    work.mkdir(exist_ok=True)
    sc_list = story_scenes()
    only = {int(x) for x in a.only.split(",")} if a.only else None
    voice = json.loads((a.voice / "index.json").read_text()) if a.voice else {}

    ct_lines: list[str] = []
    cd_lines: list[str] = []
    if (A / "ct_result.json").exists():  # source 1 only
        ct = json.loads((A / "ct_result.json").read_text())
        ct_lines = [
            "$ python -m ml.data.make_dataset fetch --out datasets/vehicles",
            *(A / "dataset.txt").read_text().splitlines(),
            "$ python -m ml.pipeline.ct --module vehicle_yolo11s_coco --data datasets/vehicles",
            "# train (load COCO-pretrained) → export ONNX → evaluate → register → gate",
            *json.dumps({k: ct[k] for k in ("module", "version", "metrics", "gate")}, indent=2).splitlines(),
            "$ python -m ml.pipeline.fetch_model --module vehicle_yolo11s_coco --version @champion",
            *(A / "fetch.txt").read_text().splitlines(),
        ]
    if (A / "cd_push.log").exists():
        keep = re.compile(r"^(\$|#|\{|Step (1|17)/|Successfully|Login Succeeded|\w+: digest|[0-9a-f-]{36}$)")
        cd_lines = [x for x in (A / "cd_push.log").read_text().splitlines() if keep.search(x)]
        cd_lines = [x if not x.startswith("Step 1/") else x[:90] + "…" for x in cd_lines]
    dets = {
        m: json.loads(f.read_text())
        for m in ("normal", "dark", "blur")
        if (f := A / f"det_{m}.json").exists()
    }
    if (A / "det_normal12.json").exists():
        dets["normal12"] = json.loads((A / "det_normal12.json").read_text())
    for f in A.glob("v2/det_*.json"):  # source 2: det_<model>_<mode>.json
        dets[f.stem[4:]] = json.loads(f.read_text())

    def term_lines(sc: dict) -> list[str]:
        if sc["src"] == "ct":
            return ct_lines
        if sc["src"] == "cd":
            return cd_lines
        lines = (A / sc["src"]).read_text().splitlines()
        if sc.get("keep"):
            lines = [x for x in lines if re.search(sc["keep"], x)]
        return [x[:118] + "…" if len(x) > 119 else x for x in lines][-sc.get("tail", 29) :]

    from playwright.sync_api import sync_playwright

    segments, events, t = [], [], 0.0
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=a.chromium)
        pg = b.new_page(viewport={"width": W, "height": H})

        def still(html_doc: str, path: Path) -> Path:
            pg.set_content(html_doc)
            pg.wait_for_timeout(150)
            pg.screenshot(path=str(path))
            return path

        for i, sc in enumerate(sc_list):
            caps = sc["cap"]
            kind = sc["kind"]
            fixed = {
                "clip": sc.get("seconds"),
                "timelapse": sc.get("seconds"),
                "versus": sc.get("seconds"),
                "extract": sc.get("seconds"),
                "termlapse": sc.get("seconds"),
                "ui": None,
            }.get(kind)
            if kind == "ui":
                fixed = (
                    float(
                        subprocess.check_output(
                            [
                                "ffprobe",
                                "-v",
                                "error",
                                "-show_entries",
                                "format=duration",
                                "-of",
                                "csv=p=0",
                                str(A / "ui.webm"),
                            ]
                        )
                    )
                    - 1.4
                )
            if fixed:
                dur = fixed
                cds = [dur / len(caps)] * len(caps)
            else:
                cds = [cap_seconds(c) for c in caps]
                dur = sum(cds)
            if voice:  # every caption stays on screen at least as long as it is read
                need = [VOICE_LEAD + voice[c]["seconds"] / a.voice_tempo + VOICE_TAIL for c in caps]
                need[-1] += SCENE_BEAT
                if fixed and kind != "ui":  # a moving scene adapts its pace to the narration
                    dur = max(sum(need), min(dur, sum(need) + FIXED_BEAT))
                if fixed:
                    dur = max(dur, sum(need))
                    extra = (dur - sum(need)) / len(caps)
                    cds = [n + extra for n in need]
                    sc = {**sc, "seconds": dur}
                else:
                    cds = need
                    dur = sum(cds)
            seg = work / f"s{i:02d}.mp4"
            if (only is None or i in only) and not (a.reuse and seg.exists()):
                png = work / f"s{i:02d}.png"
                if kind == "title":
                    encode_still(still(html_title(sc), png), seg, dur)
                elif kind == "arch":
                    encode_still(still(html_arch(), png), seg, dur)
                elif kind == "section":
                    encode_still(still(html_section(sc), png), seg, dur)
                elif kind == "node":
                    encode_still(still(html_node(sc), png), seg, dur)
                elif kind == "term":
                    encode_still(still(html_term(sc, term_lines(sc)), png), seg, dur)
                elif kind == "timelapse":
                    encode_frames(timelapse_frames(A / sc["dir"], sc, dur), seg)
                elif kind == "road":
                    encode_still(still(html_road(sc), png), seg, dur)
                elif kind == "chain":
                    encode_still(still(html_chain(sc), png), seg, dur)
                elif kind == "gate":
                    encode_still(still(html_gate(sc), png), seg, dur)
                elif kind == "html":
                    encode_still(still(page(sc["body"], sc["lane"], sc.get("bar", "")), png), seg, dur)
                elif kind == "curve":
                    encode_still(still(html_curve(sc, A), png), seg, dur)
                elif kind == "testset":
                    encode_still(testset_png(sc, A, png), seg, dur)
                elif kind == "evalgrid":
                    encode_still(evalgrid_png(sc, A, png), seg, dur)
                elif kind == "termlapse":
                    encode_frames(termlapse_frames(sc, A, dur), seg)
                elif kind == "extract":
                    encode_frames(extract_frames(sc, A, dur), seg)
                elif kind == "teacher":
                    encode_still(teacher_png(sc, A, png), seg, dur)
                elif kind == "versus":
                    encode_frames(versus_frames(sc, a.clip, dets, dur), seg)
                elif kind == "story":
                    encode_still(still(html_story(), png), seg, dur)
                elif kind == "loop":
                    encode_still(still(html_loop(), png), seg, dur)
                elif kind == "credits":
                    encode_still(still(html_credits(sc), png), seg, dur)
                elif kind == "shot":
                    encode_frames(pan_frames(A / sc["img"], sc, dur), seg)
                elif kind == "clip":
                    encode_frames(clip_frames(sc, a.clip, dets["normal"]), seg, dur)
                elif kind == "ui":
                    encode_ui(A / "ui.webm", seg, 1.4, dur)
                elif kind == "drift":
                    encode_frames(
                        drift_frames(
                            {"normal": dets["normal12"], "dark": dets["dark"], "blur": dets["blur"]},
                            a.clip,
                            dur,
                        ),
                        seg,
                    )
                subprocess.run(
                    [
                        "ffmpeg",
                        "-loglevel",
                        "error",
                        "-y",
                        "-ss",
                        f"{min(dur / 2, 2.0):.2f}",
                        "-i",
                        str(seg),
                        "-frames:v",
                        "1",
                        str(work / f"preview{i:02d}.jpg"),
                    ],
                    check=True,
                )
                print(f"scene {i:02d} {kind:8s} {dur:5.1f}s", flush=True)
            # durations come from the encoded file so captions never drift from the picture
            real = (
                dur
                if not seg.exists()
                else float(
                    subprocess.check_output(
                        [
                            "ffprobe",
                            "-v",
                            "error",
                            "-show_entries",
                            "format=duration",
                            "-of",
                            "csv=p=0",
                            str(seg),
                        ]
                    )
                )
            )
            k = real / dur
            for c, cd in zip(caps, cds, strict=True):
                events.append((t, t + cd * k - 0.08, c))
                t += cd * k
            segments.append(seg)
        b.close()
    if only is not None:
        return

    (work / "list.txt").write_text("".join(f"file '{s}'\n" for s in segments))
    ass = work / "captions.ass"
    ass.write_text(
        ASS_HEAD + "".join(f"Dialogue: 0,{ts(s, '.')},{ts(e, '.')},Cap,,0,0,0,,{c}\n" for s, e, c in events)
    )
    srt = a.out.with_suffix(".vi.srt")
    v = a.speed
    srt.write_text(
        "".join(
            f"{n}\n{ts(s / v, ',')} --> {ts(e / v, ',')}\n{c}\n\n" for n, (s, e, c) in enumerate(events, 1)
        )
    )
    a.out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(work / "list.txt"),
            "-vf",
            f"ass={ass}" + (f",setpts=PTS/{a.speed}" if a.speed != 1.0 else ""),
            "-c:v",
            "libx264",
            "-preset",
            "slow",
            "-crf",
            a.crf,
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(FPS),
            "-movflags",
            "+faststart",
            "-an",
            str(a.out),
        ],
        check=True,
    )
    if voice:
        add_audio(a, voice, events, t, work)
    print(f"wrote {a.out} ({a.out.stat().st_size / 1e6:.1f} MB, {t / a.speed:.0f} s) and {srt}")


if __name__ == "__main__":
    main()
