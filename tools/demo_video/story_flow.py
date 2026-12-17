"""Source 2: two real journeys to production, ~5 min (docs/demo/README.md).

1. Code: push → CI red → fix → CI green → CD → live (PR #54, #55, 2026-12-15 16:31–16:45).
2. Model: test video → data → CT (train, benchmark) → gate (worse: reject, better: release PR) → CI → CD →
   the same test video again (PR #50–#52, 15:17–15:30; local fine-tune of vehicle_yolo11n).

Assets: live/ (recording: tl/, tl2/, shots/, *.log), v2/ (det_<model>_<mode>.json, shots/, eval_preds.json,
dataset/, manifest_live.json, train/v1_history.json, diff and API logs).
Build: python tools/demo_video/build.py --story story_flow --assets DIR --clip CLIP --out docs/demo/flow-demo.mp4
"""

from __future__ import annotations

GH = "github.com/Chinhvn113/mlops-vehicle"
FLOW = "127.0.0.1:8095/flow · make hub · nhánh demo/live"
GH_BOX = (0, 270, 1920, 1100)

CODE_STEPS = [
    ("Push code", "PR #54", "Code", "16:31"),
    ("CI đỏ", "unit test bắt lỗi", "CI", "16:34"),
    ("Sửa", "1 dòng", "Code", "16:35"),
    ("CI xanh", "6/6 job", "CI", "16:38"),
    ("CD", "Harbor → PR #55 → Argo CD", "CD", "16:39"),
    ("Live", "/ready có git_sha", "Serving", "16:45"),
]
MODEL_STEPS = [
    ("Video test", "đêm: bỏ sót xe", "Serving", "yolo11n_coco"),
    ("Dữ liệu", "PR #50 · 225 ảnh test", "Code", "15:17"),
    ("CT", "train → benchmark", "CT", "15:17"),
    ("Gate", "tệ hơn: reject · tốt hơn: PR", "CT", "15:21"),
    ("CI", "PR release #51", "CI", "15:21"),
    ("CD", "Harbor → Argo CD", "CD", "15:24"),
    ("Video test", "model mới", "Serving", "15:30"),
]


def _row(label: str, color: str, steps: list[tuple[str, str]], total: str) -> str:
    pills = '<span style="color:#56606f;font-size:26px">→</span>'.join(
        f'<span style="padding:10px 14px;border-radius:12px;border:2px solid {c};font-size:23px">{t}</span>'
        for t, c in steps
    )
    return f"""<div style="margin:34px 0"><div style="font-size:34px;font-weight:700;color:{color};margin-bottom:16px">{label}</div>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">{pills}</div>
      <div class="mono" style="font-size:26px;color:#9aa4b5;margin-top:14px">{total}</div></div>"""


RED, GREEN, GREY, CT, CI, CD = "#ff5d5d", "#3ecf8e", "#56606f", "#b388ff", "#4cc9f0", "#3ecf8e"
RECAP = (
    '<div class="main"><h2>Hai con đường, một nguyên tắc</h2>'
    '<div class="sub">Không gì tới production khi chưa qua kiểm tra tự động và một lần người duyệt merge</div>'
    + _row(
        "Code",
        "#e8eaf0",
        [
            ("push PR #54", GREY),
            ("CI ✗ unit test", RED),
            ("sửa 1 dòng", GREY),
            ("CI ✓", GREEN),
            ("CD: image 8243bac", CD),
            ("PR #55", GREY),
            ("Argo CD", CD),
            ("live", GREEN),
        ],
        "16:31:35 → 16:45:08 · 13 phút 33 giây",
    )
    + _row(
        "Model",
        CT,
        [
            ("dữ liệu PR #50", GREY),
            ("yolo11n_coco ✗", RED),
            ("fine-tune 15 epoch ✗", RED),
            ("yolo11s_coco ✓", GREEN),
            ("PR #51", GREY),
            ("CI ✓", GREEN),
            ("CD · PR #52", CD),
            ("live", GREEN),
        ],
        "15:17:09 → 15:30:31 · 13 phút 24 giây",
    )
    + "</div>"
)


def scenes() -> list[dict]:
    s: list[dict] = [
        {
            "kind": "title",
            "title": "Từ code và dữ liệu đến production",
            "sub": "CI · CT · CD chạy thật trên AWS · 15/12/2026",
            "cap": [
                "Hai con đường đưa thay đổi vào production, chạy thật trên một nền tảng AWS dựng hôm nay.",
                "Một: lập trình viên push code. Hai: có dữ liệu mới và model mới. Cả hai đều phải qua kiểm tra tự động.",
            ],
        },
        {
            "kind": "arch",
            "cap": [
                "GitHub Actions chạy CI, CT và CD. Máy EC2 ci có Harbor và Jenkins; máy k8s có k3s, Argo CD và MLflow.",
                "Không ai deploy bằng tay: mọi thay đổi đi qua pull request, và Argo CD đồng bộ cluster theo git.",
            ],
        },
        # ------------------------------------------------------------ 1. code
        {
            "kind": "road",
            "title": "Con đường 1 · push code",
            "sub": "Tính năng nhỏ: /ready trả thêm git sha, để biết bản code nào đang chạy cùng model nào",
            "steps": CODE_STEPS,
            "bar": "push code → CI → CD",
            "at": 0,
            "cap": ["Con đường thứ nhất: lập trình viên thay đổi code serving và mở pull request."],
        },
        {
            "kind": "term",
            "lane": "Code",
            "src": "v2/diff1.log",
            "title": "commit 1 · PR #54 vào nhánh demo/live",
            "cap": [
                "Commit đầu sửa hai file trong app/ và cập nhật unit test.",
                "Nó có một lỗi thật: quên giá trị mặc định khi biến môi trường GIT_SHA không có.",
            ],
        },
        {
            "kind": "timelapse",
            "lane": "CI",
            "dir": "live/tl2",
            "range": (5, 46),
            "section": ("CI", "CI"),
            "width": 1760,
            "url": FLOW,
            "seconds": 15.0,
            "cap": [
                "Mở PR là CI tự chạy: 6 job song song trên GitHub runner.",
                "Job lint + unit + contract tests chuyển đỏ. ci-ok là check bắt buộc, nên PR không merge được.",
            ],
        },
        {
            "kind": "shot",
            "lane": "CI",
            "img": "v2/shots/gh_ci54_fail.png",
            "url": f"{GH}/actions/runs/49508609337",
            "box": (0, 270, 1920, 1580),
            "cap": ["Trên GitHub: 4 job xanh, nhưng job unit test đỏ kéo ci-ok đỏ theo, và cả PR bị chặn."],
        },
        {
            "kind": "term",
            "lane": "CI",
            "src": "v2/ci_fail.log",
            "title": "log CI · tests/test_api.py",
            "cap": [
                "Log chỉ đúng chỗ sai: git_sha ra None, còn test chờ chuỗi unknown. Lỗi bị chặn trước production."
            ],
        },
        {
            "kind": "term",
            "lane": "Code",
            "src": "v2/diff2.log",
            "title": "commit 2 · sửa lỗi",
            "cap": ["Sửa một dòng, thêm giá trị mặc định. Chạy lại test ở máy, rồi push lên cùng PR."],
        },
        {
            "kind": "timelapse",
            "lane": "CI",
            "dir": "live/tl2",
            "range": (50, 100),
            "section": ("CI", "CI"),
            "width": 1760,
            "url": FLOW,
            "seconds": 13.0,
            "cap": [
                "CI chạy lại trên commit mới: cả 6 job xanh sau 3 phút. Người duyệt merge PR #54 lúc 16:39:15.",
            ],
        },
        {
            "kind": "timelapse",
            "lane": "CD",
            "dir": "live/tl2",
            "range": (100, 176),
            "section": ("CD", "CD"),
            "width": 2420,
            "height": 480,
            "split": 1055,
            "url": FLOW,
            "seconds": 22.0,
            "cap": [
                "Code serving đổi, nên Build & release tự chạy: build image 8243bac, smoke test, đẩy lên Harbor, Trivy quét.",
                "Bot mở PR deploy #55, chỉ đổi tag image. CI xanh, người duyệt merge lúc 16:44:26.",
                "Argo CD thấy git đổi và rolling update: pod mới sẵn sàng rồi mới thay pod cũ.",
            ],
        },
        {
            "kind": "shot",
            "lane": "CD",
            "img": "v2/shots/argocd_api.png",
            "url": "argocd.44-205-183-123.sslip.io/applications/argocd/api",
            "box": (276, 0, 1920, 800),
            "cap": ["Argo CD: app api Synced với commit của PR #55, ReplicaSet mới rev 3 đang chạy."],
        },
        {
            "kind": "term",
            "lane": "CD",
            "src": "v2/api_after.log",
            "title": "API thật trên k3s",
            "cap": [
                "42 giây sau merge, API thật trả về git_sha. Từ push đến live: 13 phút 33 giây, có 2 lần người duyệt merge.",
            ],
        },
        # ------------------------------------------------------------ 2. model
        {
            "kind": "road",
            "title": "Con đường 2 · dữ liệu mới, model mới",
            "sub": "Bắt đầu từ video test, kết thúc ở chính video test đó",
            "steps": MODEL_STEPS,
            "bar": "video test → CT → CI → CD → video test",
            "at": 0,
            "cap": [
                "Con đường thứ hai bắt đầu từ video test: camera giao thông, qua model đang cấu hình chạy, yolo11n_coco."
            ],
        },
        {
            "kind": "versus",
            "lane": "Serving",
            "title": "Video test · model đang chạy: vehicle_yolo11n_coco v1",
            "panels": [
                {"det": "n_normal", "mode": "normal", "label": "Ban ngày", "color": "#e8eaf0"},
                {"det": "n_dark", "mode": "dark", "label": "Ban đêm (độ sáng ×0.15)", "color": "#ff7eb6"},
            ],
            "start": 5.0,
            "seconds": 14.0,
            "cap": [
                "Ban ngày model tìm được trung bình 1,45 xe mỗi frame. Cùng đoạn đó nhưng tối như ban đêm: chỉ 0,71.",
                "Video không có nhãn nên chỉ thấy vấn đề. Để đo và thay model, cần test set có nhãn và CT.",
            ],
        },
        {
            "kind": "testset",
            "lane": "CT",
            "title": "Test set có nhãn · data/manifest.json trên nhánh demo/live",
            "manifest": "v2/manifest_live.json",
            "images": "v2/dataset/images/test",
            "batches": [
                ("base", "Bộ gốc", "#9aa4b5"),
                ("batch-01", "Batch 01", "#9aa4b5"),
                ("batch-02-night", "Ảnh đêm", "#ff7eb6"),
                ("batch-03", "Mới · PR #50", "#ffb000"),
            ],
            "cap": [
                "Test set có nhãn nằm trong git: 225 ảnh, trong đó 50 ảnh đêm mô phỏng đúng camera trong video.",
                "PR #50 thêm 50 ảnh mới. CI kiểm, merge lúc 15:17:09, manifest đổi, và CT tự chạy.",
            ],
        },
        {
            "kind": "chain",
            "lane": "CT",
            "title": "CT · ct.yml",
            "sub": "Chạy trên GitHub runner, ghi mọi version vào MLflow trên máy k8s",
            "bar": "Continuous Training",
            "nodes": [
                ("Kiểm MLflow", "registry trên máy k8s còn sống?", "GitHub runner", "5s"),
                ("Dữ liệu", "dựng 225 ảnh test từ manifest, kiểm hash", "GitHub runner", "10s"),
                ("Train", "module trong release.env: yolo11n_coco", "GitHub runner", "18s cả 3 bước"),
                ("Benchmark", "mAP50 và độ trễ p95 trên 225 ảnh", "GitHub runner", "↑"),
                ("Gate", "so ngưỡng và so champion", "MLflow · k8s", "✗ rejected"),
                ("Retrain fallback", "tệ hơn: gọi lại CT với yolo11s_coco", "GitHub runner", "9s"),
                ("PR release", "lượt 2 qua gate: bot mở PR #51", "GitHub runner", "17s"),
            ],
            "cap": [
                "CT gồm các node này. Gate là chỗ quyết định: tệ hơn thì dừng và thử phương án dự phòng.",
                "Tốt hơn thì mở PR release. CT không bao giờ tự deploy.",
            ],
        },
        {
            "kind": "timelapse",
            "lane": "CT",
            "dir": "live/tl",
            "range": (930, 1000),
            "section": ("CT", "CT"),
            "width": 2100,
            "height": 900,
            "url": FLOW,
            "seconds": 20.0,
            "cap": [
                "CT chạy thật lúc 15:17. Lượt đầu, yolo11n_coco bị gate từ chối, và job retrain tự chạy.",
                "Lượt hai với yolo11s_coco qua gate. Bot mở PR #51 lúc 15:21:31, không ai can thiệp.",
            ],
        },
        {
            "kind": "evalgrid",
            "lane": "CT",
            "title": "Benchmark · cùng ảnh test, hai model",
            "preds": "v2/eval_preds.json",
            "images": "v2/dataset/images/test",
            "models": ["yolo11n_coco v1", "yolo11s_coco v1"],
            "rows": [("000000563702.jpg", "Ảnh đêm"), ("000000393093.jpg", "Ảnh mới\nPR #50")],
            "cap": [
                "Benchmark nhìn tận mắt: trái là nhãn thật, giữa là yolo11n, phải là yolo11s.",
                "Trên 50 ảnh đêm, yolo11n tìm đúng 12% số xe, yolo11s 21%. Trên 50 ảnh mới: 30% so với 41%.",
            ],
        },
        {
            "kind": "curve",
            "title": "Train thật: fine-tune vehicle_yolo11n 15 epoch trên 350 ảnh",
            "sub": "Chạy local với cùng pipeline ct.py, cùng 225 ảnh test, ghi vào MLflow",
            "history": "v2/train/v1_history.json",
            "loss": [
                ("train_train_box_loss", "box loss", "#4cc9f0"),
                ("train_train_cls_loss", "cls loss", "#b388ff"),
            ],
            "metric": [("train_metrics_mAP50", "val mAP50", "#ffb000")],
            "result": {"map50": "0.277", "p95": "92", "verdict": "REJECTED · dưới ngưỡng 0.30"},
            "cap": [
                "Còn đây là một model train thật: fine-tune vehicle_yolo11n 15 epoch. Loss giảm, mAP trên tập val tăng: model đang học.",
                "Nhưng benchmark trên test set chỉ được 0,277, dưới ngưỡng 0,30. 350 ảnh train là quá ít để vượt model COCO có sẵn.",
            ],
        },
        {
            "kind": "gate",
            "title": "Gate: chỉ model đủ tốt mới đi tiếp",
            "sub": "Ngưỡng trong modules/<module>/module.yaml · cùng 225 ảnh test",
            "blocks": [
                (
                    "mAP50 · vạch đứt = ngưỡng của module",
                    [
                        ("yolo11n_coco v1", 0.414, 0.45, False, "REJECT"),
                        ("vehicle_yolo11n v1 · train 15 epoch", 0.277, 0.30, False, "REJECT"),
                        ("yolo11s_coco v1", 0.547, 0.45, True, "PASS → PR #51"),
                    ],
                    0.7,
                    "",
                ),
                (
                    "độ trễ p95 · vạch đứt = tối đa 300 ms",
                    [
                        ("yolo11n_coco v1", 21, 300, True, "ok"),
                        ("vehicle_yolo11n v1", 92, 300, True, "ok"),
                        ("yolo11s_coco v1", 93, 300, True, "ok"),
                    ],
                    350,
                    " ms",
                ),
            ],
            "cap": [
                "Ba ứng viên, cùng một thước đo. Hai model tệ hơn bị reject: dừng lại trong MLflow, không bao giờ tới production.",
                "yolo11s_coco tốt hơn hẳn: mAP50 0,547, p95 93 ms. Chỉ nó được mở PR release.",
                "Gate cũng chặn model mới nếu tụt quá 0,02 so với champion hiện tại.",
            ],
        },
        {
            "kind": "shot",
            "lane": "CT",
            "img": "live/shots/gh_pr51.png",
            "url": f"{GH}/pull/51",
            "box": (0, 260, 1360, 1300),
            "cap": ["PR #51 do bot mở, kèm bảng metric. Merge PR này là quyết định của con người."],
        },
        {
            "kind": "shot",
            "lane": "CI",
            "img": "v2/shots/gh_ci51.png",
            "url": f"{GH}/actions/runs/49496553205",
            "box": GH_BOX,
            "cap": ["PR release cũng phải qua CI: 6 job xanh sau 2 phút 56 giây. Merge lúc 15:24:50."],
        },
        {
            "kind": "timelapse",
            "lane": "CD",
            "dir": "live/tl",
            "range": (1010, 1080),
            "section": ("CD", "CD"),
            "width": 2420,
            "height": 470,
            "split": 1055,
            "url": FLOW,
            "seconds": 18.0,
            "cap": [
                "CD giống hệt con đường code: build image với đúng model v1 tải từ MLflow, Harbor quét, bot mở PR deploy #52.",
                "Merge lúc 15:29:39, Argo CD đồng bộ sau 38 giây. 15:30:31: API báo vehicle_yolo11s_coco v1 sẵn sàng.",
            ],
        },
        {
            "kind": "road",
            "title": "Con đường 2 · dữ liệu mới, model mới",
            "sub": "Bắt đầu từ video test, kết thúc ở chính video test đó",
            "steps": MODEL_STEPS,
            "bar": "video test → CT → CI → CD → video test",
            "at": 6,
            "cap": ["Quay lại đúng video test ban đầu, giờ với model vừa được phát hành."],
        },
        {
            "kind": "versus",
            "lane": "Serving",
            "title": "Video test ban đêm · trước và sau một vòng CT → CI → CD",
            "panels": [
                {"det": "n_dark", "mode": "dark", "label": "Trước · yolo11n_coco v1", "color": "#ff5d5d"},
                {"det": "s_dark", "mode": "dark", "label": "Sau · yolo11s_coco v1", "color": "#3ecf8e"},
            ],
            "start": 5.0,
            "seconds": 16.0,
            "cap": [
                "Cùng đoạn video ban đêm. Trái là model cũ: 0,71 xe mỗi frame. Phải là model mới: 1,53, hơn gấp đôi.",
                "Ban ngày cũng tăng từ 1,45 lên 2,21. Đoạn này chạy local với đúng hai file model tải từ MLflow.",
            ],
        },
        {
            "kind": "html",
            "lane": "Serving",
            "bar": "tóm tắt",
            "body": RECAP,
            "cap": [
                "Lỗi code bị CI chặn. Model tệ hơn bị gate chặn. Chỉ thay đổi đã qua kiểm tra mới tới người dùng.",
                "Mọi bước để lại dấu vết: PR, run, version trong MLflow, image trong Harbor, lần sync trong Argo CD.",
            ],
        },
        {"kind": "credits", "cap": ["Mã nguồn, issue #48 và PR #49 nằm trên GitHub."]},
    ]
    return s
