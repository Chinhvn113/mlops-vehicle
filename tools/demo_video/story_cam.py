"""Source 3: code and model, both from the test video, ~5.5 min (docs/demo/README.md).

1. Code: push → CI red → fix → CI green → CD → live (PR #54, #55; scenes shared with story_flow).
2. Model: the test video → frames cut out of the same camera video → teacher labels → CT trains
   twice: 1 epoch (worse than production → rejected) and 12 epochs (better → release PR) → CI → CD →
   the same test video with the new model.

Assets: live/ (recordings), v2/ (source 2), v3/ (camera dataset, CT logs and results, shots, detections).
Build: python tools/demo_video/build.py --story story_cam --assets DIR --clip CLIP --out docs/demo/ct-video-demo.mp4
"""

from __future__ import annotations

from story_flow import CD, CT, GREEN, GREY, RED, _row
from story_flow import scenes as flow_scenes

GH = "github.com/Chinhvn113/mlops-vehicle"
FLOW = "127.0.0.1:8095/flow · make hub · nhánh demo/live"
VIDEO = "/mnt/d/Me/2026-2027/DevOps/mlops-vehicle/datasets/youtube/strams_full_720.mp4"
R = {  # from the real run: v3/result_A.json, v3/result_B.json, PRs #59 and #60
    "prod_map50": "0,464",
    "a_map50": "0,294",
    "b_map50": "0,817",
}

# lines of the CT log worth showing: command, epochs, benchmark summaries, the gate decision
KEEP = (
    r"^(\$|4bc9df0|Starting training|\s+Epoch|\s+\d+/\d+\s+\S+G\s|\s+all\s|production |"
    r"\s*\"(module|version|map50|latency_p95_ms|passed)\"|\s*\"map50[=<])"
)

MODEL_STEPS = [
    ("Video test", "model đang chạy bỏ sót xe", "Serving", "yolo11s_coco"),
    ("Cắt frame", "từ chính video camera đó", "CT", "770 · 68 · 130"),
    ("Gán nhãn", "yolo11x tự động", "CT", "2470 xe"),
    ("Train", "fine-tune yolo11n", "CT", "1 và 12 epoch"),
    ("Gate", "tốt hơn production?", "CT", "✗ 0,294 · ✓ 0,817"),
    ("CI → CD", "PR #59 → PR #60 → Argo CD", "CD", "23:27 → 23:39"),
    ("Video test", "model mới", "Serving", "yolo11n_cam v2"),
]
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
            ("cắt frame từ video", GREY),
            ("yolo11x gán nhãn", GREY),
            ("1 epoch: 0,294 ✗", RED),
            ("12 epoch: 0,817 ✓", GREEN),
            ("PR #59", GREY),
            ("CI ✓", GREEN),
            ("CD · PR #60", CD),
            ("live", GREEN),
        ],
        "CT 22:15 → 23:26 trên CPU · PR release 23:27:12 → live 23:39:03 · 11 phút 51 giây",
    )
    + "</div>"
)


def scenes() -> list[dict]:
    code = flow_scenes()[2:12]  # road, diff, CI red, CI log, fix, CI green, CD, Argo CD, API
    s: list[dict] = [
        {
            "kind": "title",
            "title": "Từ video test đến model mới",
            "sub": "push code → CI → CD  ·  train → benchmark → deploy hoặc reject · chạy thật 15/12/2026",
            "cap": [
                "Hai con đường vào production, chạy thật trên nền tảng AWS: thay đổi code, và model mới train từ chính video test.",
                "Cả hai đều phải qua kiểm tra tự động. Thứ không đạt sẽ bị chặn lại trước khi tới người dùng.",
            ],
        },
        *code,
        # ------------------------------------------------------------ model
        {
            "kind": "road",
            "title": "Con đường 2 · train model mới từ video test",
            "sub": "Lấy ảnh từ chính camera trong video, train, và chỉ deploy khi tốt hơn model đang chạy",
            "bar": "video test → CT → CI → CD → video test",
            "steps": MODEL_STEPS,
            "at": 0,
            "cap": ["Con đường thứ hai bắt đầu từ video test, qua model đang chạy production: yolo11s_coco."],
        },
        {
            "kind": "versus",
            "lane": "Serving",
            "title": "Video test · model đang chạy: vehicle_yolo11s_coco v1",
            "panels": [
                {"det": "s_normal", "mode": "normal", "label": "Ban ngày", "color": "#e8eaf0"},
                {"det": "s_dark", "mode": "dark", "label": "Ban đêm (độ sáng ×0.15)", "color": "#ff7eb6"},
            ],
            "start": 5.0,
            "seconds": 12.0,
            "cap": [
                "Ban ngày model bắt được 2,21 xe mỗi frame. Cùng đoạn đó nhưng tối như ban đêm: 1,53, sót khá nhiều xe.",
                "Model này train trên ảnh COCO, chưa bao giờ thấy camera này. Ta lấy ảnh từ chính camera để dạy nó.",
            ],
        },
        {
            "kind": "extract",
            "title": "ml/data/video_frames.py · cắt frame từ video camera 35 phút, chia theo thời gian",
            "manifest": "v3/video_manifest.json",
            "images": "v3/dataset/images",
            "video": VIDEO,
            "duration": 2093.0,
            "seconds": 22.0,
            "cap": [
                "Video gốc dài 35 phút, cùng một camera. Đoạn video test 18:30 đến 19:35 thành tập test, mỗi giây một frame.",
                "Train lấy mỗi 3 giây từ các phút khác, val từ 15:00 đến 18:00. Hai bên đoạn test bỏ trống 30 giây.",
                "Vì hai frame liền nhau gần như giống hệt: nếu chia ngẫu nhiên, model sẽ thấy trước đáp án của bài test.",
            ],
        },
        {
            "kind": "teacher",
            "title": "Gán nhãn tự động · manifest trong git, frame thì không",
            "manifest": "v3/video_manifest.json",
            "images": "v3/dataset/images",
            "file": "f0116900.jpg",
            "teacher": "yolo11x",
            "cap": [
                "Frame chưa có nhãn. Model lớn yolo11x gán nhãn tự động: 2470 xe trên 968 ảnh.",
                "Một phần frame có thêm bản làm tối như ban đêm, giữ nguyên nhãn: làm tối không làm xe dịch chuyển.",
                "Git giữ manifest: mốc thời gian, hash và nhãn. Frame không commit, vì video không phải của ta.",
            ],
        },
        {
            "kind": "chain",
            "lane": "CT",
            "title": "CT · ml/pipeline/ct.py --compare-production",
            "sub": "Chạy trên máy operator (CPU), ghi mọi version vào MLflow trên máy k8s",
            "bar": "Continuous Training",
            "nodes": [
                ("Kiểm MLflow", "registry trên máy k8s còn sống?", "máy operator", "1s"),
                ("Train", "fine-tune yolo11n trên 770 ảnh train", "máy operator", "1 / 12 epoch"),
                ("Export ONNX", "đúng file sẽ phục vụ", "máy operator", "✓"),
                ("Benchmark", "mAP50, p95 trên 130 ảnh test", "máy operator", "✓"),
                ("Benchmark production", "model trong release.env, cùng 130 ảnh", "MLflow · k8s", "0.464"),
                ("Gate", "phải tốt hơn production", "MLflow · k8s", "✗ / ✓"),
            ],
            "cap": [
                "CT có thêm một bước: benchmark luôn model đang chạy production trên cùng 130 ảnh test.",
                "Gate chỉ cho qua model mới nếu nó tốt hơn. Bước train chạy trên máy operator, vì GitHub runner không có video.",
            ],
        },
        {
            "kind": "term",
            "lane": "CT",
            "src": "v3/ct_A_view.log",
            "title": "CT lượt 1 · train 1 epoch · máy operator → MLflow trên k8s",
            "tail": 30,
            "cap": [
                "Lượt 1: train chỉ 1 epoch, như khi ai đó vội vàng. Pipeline vẫn export, benchmark và hỏi gate.",
                f"mAP50 {R['a_map50']}, còn model đang chạy được {R['prod_map50']}. Tệ hơn production: gate REJECT, model dừng lại trong MLflow.",
            ],
        },
        {
            "kind": "term",
            "lane": "CT",
            "src": "v3/ct_B_view.log",
            "title": "CT lượt 2 · train 12 epoch · 22:15 → 23:26 trên CPU",
            "tail": 30,
            "cap": [
                "Lượt 2: cùng dữ liệu, train đủ 12 epoch. Không có GPU nên mất 71 phút trên CPU của máy operator.",
                f"Trên 130 ảnh test, model mới đạt mAP50 {R['b_map50']}. Model production, chấm lại ngay sau đó trên cùng ảnh: {R['prod_map50']}.",
            ],
        },
        {
            "kind": "curve",
            "title": "MLflow · run 210ba88c · vehicle_yolo11n_cam v2",
            "sub": "Lịch sử từng epoch do ct.py ghi lên MLflow trên máy k8s",
            "history": "v3/train/b_history.json",
            "loss": [
                ("train_train_box_loss", "box loss", "#4cc9f0"),
                ("train_train_cls_loss", "cls loss", "#b388ff"),
            ],
            "metric": [("train_metrics_mAP50", "val mAP50", "#ffb000")],
            "result": {"map50": "0.817", "p95": "211", "n": 130, "verdict": "PASS · hơn production 0.464"},
            "cap": [
                "Loss giảm đều qua 12 epoch, mAP trên tập val (15:00 đến 18:00 của video) lên 0,93.",
                "Con số quyết định là trên tập test, đoạn model chưa từng thấy: 0,817.",
            ],
        },
        {
            "kind": "gate",
            "title": "Gate: phải tốt hơn model đang chạy",
            "sub": "Cùng 130 ảnh test cắt từ video test · ngưỡng trong modules/vehicle_yolo11n_cam/module.yaml",
            "blocks": [
                (
                    "mAP50 · vạch đứt = production yolo11s_coco v1 trên cùng ảnh: 0,464",
                    [
                        ("lượt 1 · 1 epoch", 0.294, 0.464, False, "REJECT"),
                        ("lượt 2 · 12 epoch", 0.817, 0.464, True, "PASS → PR #59"),
                    ],
                    1.0,
                    "",
                ),
                (
                    "độ trễ p95 · vạch đứt = tối đa 300 ms",
                    [
                        ("lượt 1 · 1 epoch", 165, 300, True, "ok"),
                        ("lượt 2 · 12 epoch", 211, 300, True, "ok"),
                    ],
                    350,
                    " ms",
                ),
            ],
            "cap": [
                "Lượt 1 thua production và còn dưới ngưỡng tối thiểu 0,30: bị reject, chỉ nằm lại trong MLflow.",
                "Lượt 2 gần gấp đôi production, độ trễ vẫn dưới 300 ms: được phép mở PR release.",
                "Lưu ý: nhãn do yolo11x gán, chưa có người kiểm, nên mAP ở đây là mức khớp với model thầy.",
            ],
        },
        {
            "kind": "shot",
            "lane": "CT",
            "img": "v3/shots/gh_pr59.png",
            "url": f"{GH}/pull/59",
            "box": (0, 260, 1360, 1300),
            "cap": [
                "PR #59 chỉ đổi 2 dòng trong deploy/release.env, kèm bảng so sánh với production.",
                "PR được mở theo đúng bước của ct.yml, chỉ khác là CT lần này chạy trên máy operator.",
            ],
        },
        {
            "kind": "timelapse",
            "lane": "CI",
            "dir": "live/tl3",
            "range": (819, 850),
            "section": ("CI", "CI"),
            "width": 1760,
            "url": FLOW,
            "seconds": 11.0,
            "cap": [
                "PR release cũng phải qua CI như mọi thay đổi code: 6 job xanh. Người duyệt merge lúc 23:31:00."
            ],
        },
        {
            "kind": "timelapse",
            "lane": "CD",
            "dir": "live/tl3",
            "range": (849, 940),
            "section": ("CD", "CD"),
            "width": 2420,
            "height": 480,
            "split": 1055,
            "url": FLOW,
            "seconds": 18.0,
            "cap": [
                "release.env đổi, nên Build & release tự chạy: tải đúng vehicle_yolo11n_cam v2 từ MLflow, build image, Harbor quét.",
                "Bot mở PR deploy #60, CI xanh, người duyệt merge lúc 23:37:40. Argo CD sync và rolling update.",
            ],
        },
        {
            "kind": "shot",
            "lane": "CD",
            "img": "v3/shots/argocd_api.png",
            "url": "argocd.44-205-183-123.sslip.io/applications/argocd/api",
            "box": (276, 0, 1920, 800),
            "cap": ["Argo CD: app api Synced với commit của PR #60, ReplicaSet mới rev 4 đang chạy."],
        },
        {
            "kind": "term",
            "lane": "CD",
            "src": "v3/api_after.log",
            "title": "API thật trên k3s",
            "cap": [
                "83 giây sau merge, API báo vehicle_yolo11n_cam v2. Từ lúc mở PR release đến live: 11 phút 51 giây.",
            ],
        },
        {
            "kind": "road",
            "title": "Con đường 2 · train model mới từ video test",
            "sub": "Lấy ảnh từ chính camera trong video, train, và chỉ deploy khi tốt hơn model đang chạy",
            "bar": "video test → CT → CI → CD → video test",
            "steps": MODEL_STEPS,
            "at": 6,
            "cap": ["Quay lại đúng video test ban đầu, giờ qua API production với model mới."],
        },
        {
            "kind": "versus",
            "lane": "Serving",
            "title": "Video test ban đêm · trước và sau một vòng CT → CI → CD",
            "panels": [
                {"det": "s_dark", "mode": "dark", "label": "Trước · yolo11s_coco v1", "color": "#ff5d5d"},
                {"det": "c_dark", "mode": "dark", "label": "Sau · yolo11n_cam v2", "color": "#3ecf8e"},
            ],
            "start": 5.0,
            "seconds": 14.0,
            "cap": [
                "Cùng đoạn video ban đêm. Trái là model cũ: 1,53 xe mỗi frame. Phải là model mới: 2,86.",
                "Ban ngày tăng từ 2,21 lên 2,85. Bên phải là API thật trên k3s, bên trái là file model cũ tải từ MLflow.",
            ],
        },
        {
            "kind": "html",
            "lane": "Serving",
            "bar": "tóm tắt",
            "body": RECAP,
            "cap": [
                "Lỗi code bị CI chặn. Model tệ hơn production bị gate chặn. Chỉ thay đổi đã qua kiểm tra mới tới người dùng.",
                "Mọi bước để lại dấu vết: PR, run, version trong MLflow, image trong Harbor, lần sync trong Argo CD.",
            ],
        },
        {
            "kind": "credits",
            "span": "đoạn test 18:30–19:35, frame train/val cắt từ phần còn lại (không commit)",
            "cap": ["Mã nguồn, issue #48 và PR #49 nằm trên GitHub."],
        },
    ]
    return s
