"""Scenes of the demo video, in order. Captions are Vietnamese; every number comes from a real run
(links in docs/demo/README.md). Scene kinds: title, node, shot, term, clip, ui, drift, loop.
"""

from __future__ import annotations

GH = "github.com/Chinhvn113/mlops-vehicle"

INFRA_NODES = [
    {
        "name": "Operator",
        "what": "Một lần cho mỗi môi trường, từ máy operator: Learner Lab credentials trong ~/.aws, repo đã clone.",
        "io": "infra/*.tf + ansible/  →  2 máy chủ chạy toàn bộ platform",
        "fail": "Lab hết phiên 4 giờ thì máy tự dừng; chạy lại các bước dưới vẫn idempotent.",
        "where": "máy operator · terraform, ansible (scripts/ansible.sh)",
        "cap": [
            "Phase 0: hạ tầng. Mọi thứ khác chạy trên đây, nên dựng một lần, bằng code, từ máy của operator.",
        ],
    },
    {
        "name": "terraform apply",
        "what": "VPC, subnet, security group chỉ mở 80/443, 2 EC2 (ci, k8s) với Elastic IP. Không mở cổng 22.",
        "io": "infra/main.tf  →  15 resource, domain <ip>.sslip.io",
        "fail": "plan trước apply: chỉ thêm, không sửa, không xoá gì ngoài ý muốn.",
        "where": "infra/ · terraform plan → apply · 41 giây",
        "cap": [
            "Node 1: Terraform tạo mạng và hai máy EC2: máy ci và máy k8s. Không mở SSH, chỉ có cổng 80 và 443.",
        ],
    },
    {
        "name": "bootstrap secrets",
        "what": "Sinh mật khẩu ngẫu nhiên vào SSM Parameter Store (SecureString) và đặt GitHub Actions secrets.",
        "io": "→  /mlops/* trong SSM · MLFLOW_TRACKING_* trên GitHub",
        "fail": "Secret không bao giờ nằm trong git, kể cả tfvars hay state.",
        "where": "scripts/bootstrap_secrets.py",
        "cap": [
            "Node 2: sinh secret vào SSM Parameter Store và GitHub secrets. Không có secret nào nằm trong git.",
        ],
    },
    {
        "name": "Ansible · máy ci",
        "what": "Docker, Harbor (registry + Trivy, robot accounts), Jenkins (JCasC), Caddy TLS Let's Encrypt.",
        "io": "site.yml qua SSM Session Manager  →  harbor.<ci>, jenkins.<ci>",
        "fail": "Mỗi role idempotent: chạy lại lần hai chỉ báo ok.",
        "where": "ansible/roles/{docker,harbor,jenkins,images}",
        "cap": [
            "Node 3: Ansible cấu hình máy ci qua SSM, không cần SSH: Harbor làm registry có Trivy, và Jenkins.",
        ],
    },
    {
        "name": "Ansible · máy k8s",
        "what": "k3s, cert-manager, Argo CD, MLflow (basic auth), Prometheus + Grafana + Alertmanager, dispatcher, portal.",
        "io": "→  argocd.<k8s>, mlflow.<k8s>, grafana.<k8s>, api.<k8s>",
        "fail": "Harbor phải lên trước: k3s kéo image bằng robot account của Harbor.",
        "where": "ansible/roles/{k3s,platform,mlflow,apps,portal}",
        "cap": [
            "Node 4: máy k8s chạy k3s, Argo CD, MLflow và bộ giám sát. Ansible cài xong thì giao lại cho GitOps.",
        ],
    },
    {
        "name": "Argo CD root app",
        "what": "App-of-apps: root trỏ vào deploy/argocd trong git, sinh app api và monitoring. Từ đây cluster theo git.",
        "io": "git (nhánh được theo dõi)  →  k3s",
        "fail": "Sửa tay trên cluster sẽ bị selfHeal đưa về như git.",
        "where": "ansible/roles/apps · deploy/argocd",
        "cap": [
            "Node 5: Ansible chỉ tạo app gốc của Argo CD. Mọi thứ chạy trên cluster sau đó đều do git quyết định.",
        ],
    },
]

CI_NODES = [
    {
        "name": "Trigger",
        "what": "Mọi pull request và mọi push lên main. PR do bot CT mở được chạy bằng workflow_dispatch.",
        "io": "commit trên nhánh <type>/<issue>-<slug>  →  workflow CI",
        "fail": "Run cũ cùng nhánh bị huỷ (concurrency), chỉ commit mới nhất được kiểm.",
        "where": ".github/workflows/ci.yml · on: pull_request, push",
        "cap": [
            "CI bắt đầu khi có pull request hoặc push lên main. Mỗi thay đổi đi theo issue → nhánh → PR.",
        ],
    },
    {
        "name": "lint + unit + contract",
        "what": "Ruff lint + format, pytest unit, contract test cho MỌI module (modules/base.py).",
        "io": "mã nguồn  →  báo cáo test",
        "fail": "PR đỏ, không merge được. Module sai contract bị chặn ngay ở đây.",
        "where": "job quality · 1m 10s (PR #50)",
        "cap": [
            "Node 1: lint và test. Contract test bảo đảm mọi module model đều trả cùng một định dạng JSON cho API.",
        ],
    },
    {
        "name": "train smoke",
        "what": "Dựng dataset tí hon (20 ảnh) từ manifest, chạy cả pipeline CT 1 epoch với MLflow local.",
        "io": "data/manifest.json  →  model.onnx + run MLflow tạm",
        "fail": "Code train / export / evaluate / register gãy thì biết ngay trong PR, không đợi CT thật.",
        "where": "job train-smoke · 1m 32s",
        "cap": [
            "Node 2: train smoke. Chạy thử toàn bộ code CT trên 20 ảnh, 1 epoch, để lỗi pipeline lộ ra ngay trong PR.",
        ],
    },
    {
        "name": "image + integration + Trivy",
        "what": "Build image serving (FastAPI + ONNX Runtime, không torch), chạy container, gọi /ready và /predict thật.",
        "io": "Dockerfile + model test  →  image đã kiểm",
        "fail": "Trivy thấy CVE CRITICAL → đỏ, đúng chính sách Harbor (Harbor cũng chặn pull).",
        "where": "job image · 1m 07s",
        "cap": [
            "Node 3: build image và test tích hợp trên container thật, rồi Trivy quét lỗ hổng: có CRITICAL là dừng.",
        ],
    },
    {
        "name": "terraform validate",
        "what": "terraform fmt -check và validate cho toàn bộ infra/ (cả infra/demo-vm mới).",
        "io": "*.tf  →  cấu hình hợp lệ",
        "fail": "Hạ tầng sai cú pháp không vào được main.",
        "where": "job terraform · 16s",
        "cap": ["Node 4: hạ tầng cũng là code, nên Terraform được format và validate như mọi file khác."],
    },
    {
        "name": "gitleaks",
        "what": "Quét secret trên toàn bộ lịch sử git.",
        "io": "git history  →  không có secret",
        "fail": "Lộ key / mật khẩu → đỏ. .env, state, dataset, weights không bao giờ được commit.",
        "where": "job secrets · 9s",
        "cap": ["Node 5: gitleaks quét secret trên toàn bộ lịch sử, chặn việc lỡ commit key hay mật khẩu."],
    },
    {
        "name": "ci-ok",
        "what": "Job tổng hợp: xanh khi mọi job trên xanh. Là check bắt buộc của branch protection.",
        "io": "kết quả 5 job  →  ci-ok",
        "fail": "Thiếu ci-ok xanh thì nút merge bị khoá. Merge kiểu squash.",
        "where": "job ci-ok · 3s",
        "cap": ["Node 6: ci-ok gom kết quả. main được bảo vệ: chỉ merge khi ci-ok xanh."],
    },
]

CT_NODES = [
    {
        "name": "Trigger",
        "what": "Dữ liệu mới (data/manifest.json), code modules/ hoặc ml/ đổi, lịch thứ Hai 02:00 UTC, "
        "chạy tay, hoặc alert drift (repository_dispatch).",
        "io": "sự kiện  →  workflow CT (một run tại một thời điểm)",
        "fail": "—",
        "where": ".github/workflows/ct.yml",
        "cap": [
            "CT là huấn luyện liên tục. Nó chạy khi có dữ liệu mới, khi code model đổi, theo lịch hằng tuần,"
            " hoặc khi giám sát phát hiện drift.",
        ],
    },
    {
        "name": "MLflow alive?",
        "what": "Gọi /health của MLflow trên EC2 trước khi tốn phút CI cho việc train.",
        "io": "MLFLOW_TRACKING_URI  →  ok / dừng",
        "fail": "MLflow tắt → dừng sớm. Ví dụ thật: run theo lịch 14/12 thất bại vì lab đã tắt máy.",
        "where": "job mlflow-alive · 5s",
        "cap": ["Node 1: kiểm tra MLflow còn sống. Run theo lịch ngày 14/12 dừng đúng ở đây vì lab đã tắt."],
    },
    {
        "name": "build dataset",
        "what": "Tải ảnh COCO theo manifest (id, hash, bbox), chia train / val / test. Không commit ảnh.",
        "io": "data/manifest.json  →  350 train · 75 val · 225 test",
        "fail": "Hash ảnh không khớp → dừng: dataset luôn tái lập được từ git.",
        "where": "ml/data/make_dataset.py",
        "cap": [
            "Node 2: dựng dataset từ manifest trong git. Cùng commit thì cùng dữ liệu: hôm nay 350 train, 75 val, 225 test."
        ],
    },
    {
        "name": "validate data",
        "what": "Kiểm tra số lượng, nhãn, phân bố lớp và hash test set trước khi train.",
        "io": "datasets/vehicles  →  báo cáo + test_set_hash",
        "fail": "Dữ liệu hỏng không bao giờ tới bước train.",
        "where": "ml/data/validate.py",
        "cap": [
            "Node 3: validate dữ liệu. Hash của test set được ghi lại để so sánh các model trên cùng một đề."
        ],
    },
    {
        "name": "train",
        "what": "Module quyết định cách train: yolo11*_coco dùng nguyên trọng số COCO-pretrained, vehicle_yolo11n fine-tune 15 epoch.",
        "io": "dataset + module.yaml  →  weights",
        "fail": "Module có thể khai báo `fallback:` (vd. yolo11n_coco → yolo11s_coco) để dùng khi bị gate từ chối.",
        "where": "modules/<module>/train.py",
        "cap": [
            "Node 4: train. Cách train do module quyết định, nên pipeline không phụ thuộc vào một model cụ thể."
        ],
    },
    {
        "name": "export ONNX",
        "what": "Xuất model.onnx cho ONNX Runtime CPU: image serving nhẹ, không cần torch.",
        "io": "weights  →  model.onnx",
        "fail": "—",
        "where": "modules/<module>/export.py",
        "cap": ["Node 5: export sang ONNX. Image serving chỉ cần ONNX Runtime, nhỏ và khởi động nhanh."],
    },
    {
        "name": "evaluate",
        "what": "mAP50, mAP50-95, precision, recall, latency p50 / p95 trên test set.",
        "io": "model.onnx + test set  →  metrics",
        "fail": "—",
        "where": "modules/<module>/evaluate.py",
        "cap": ["Node 6: evaluate trên 225 ảnh test: độ chính xác mAP50 và độ trễ p95."],
    },
    {
        "name": "register + gate",
        "what": "Ghi version vào MLflow (alias challenger), rồi quality gate: mAP50 ≥ 0.45, "
        "không kém champion quá 0.02, p95 ≤ 300 ms.",
        "io": "metrics  →  passed / rejected (tag gate trong MLflow)",
        "fail": "Rejected → production giữ nguyên version cũ.",
        "where": "ml/pipeline/gate.py · module.yaml gate:",
        "cap": [
            "Node 7: đăng ký version vào MLflow rồi qua quality gate:"
            " mAP50 tối thiểu 0.45, không tụt quá 0.02 so với champion, p95 không quá 300 ms.",
        ],
    },
    {
        "name": "release PR / retrain",
        "what": "Passed → alias champion + PR `release:` sửa deploy/release.env, bảng metric trong PR. "
        "Rejected → job retrain chạy CT lại với module fallback.",
        "io": "kết quả gate  →  PR release  |  CT mới",
        "fail": "Con người duyệt bằng cách merge PR release.",
        "where": "jobs release-pr, retrain",
        "cap": [
            "Node 8: qua gate thì model thành champion và bot mở PR release."
            " Bị từ chối thì tự train lại bằng phương án fallback.",
        ],
    },
]

CD_NODES = [
    {
        "name": "Trigger",
        "what": "Merge thay đổi deploy/release.env (model mới) hoặc code serving vào nhánh được theo dõi: main (hôm nay: demo/live).",
        "io": "merge PR release  →  Build & release",
        "fail": "—",
        "where": ".github/workflows/build-release.yml",
        "cap": ["CD bắt đầu khi PR release được merge, hoặc khi code serving thay đổi."],
    },
    {
        "name": "plan",
        "what": "Đọc ACTIVE_MODULE và MODEL_VERSION từ deploy/release.env.",
        "io": "release.env  →  vehicle_yolo11s_coco v1",
        "fail": "Version 0 → không có gì để release.",
        "where": "job plan · 5s (run 49497090681)",
        "cap": ["Node 1: đọc file release.env để biết module nào, version nào cần phát hành."],
    },
    {
        "name": "fetch model",
        "what": "Tải ĐÚNG version đó từ MLflow Model Registry (không lấy 'latest').",
        "io": "MLflow  →  models/<module>/model.onnx",
        "fail": "Version không tồn tại → dừng.",
        "where": "ml/pipeline/fetch_model.py",
        "cap": [
            "Node 2: tải đúng version model từ MLflow registry, không bao giờ lấy bản mới nhất một cách mơ hồ."
        ],
    },
    {
        "name": "build image",
        "what": "Model được đóng gói vào image. Tag = git sha; label ghi module và model version.",
        "io": "Dockerfile + model  →  mlops/api:<sha>",
        "fail": "—",
        "where": "Dockerfile",
        "cap": [
            "Node 3: build image có sẵn model bên trong. Tag là git sha nên biết chính xác code nào đang chạy."
        ],
    },
    {
        "name": "smoke test",
        "what": "Chạy container: /ready phải báo đúng module + version, /predict phải trả kết quả.",
        "io": "image  →  pass / fail",
        "fail": "Image hỏng không bao giờ được push.",
        "where": "scripts/smoke_test.py",
        "cap": ["Node 4: smoke test: container phải báo đúng module, đúng version và dự đoán được."],
    },
    {
        "name": "Harbor + Trivy",
        "what": "Push harbor/mlops/api:<sha>, chờ Harbor quét Trivy.",
        "io": "image  →  registry nội bộ",
        "fail": "Có CVE CRITICAL → dừng. Harbor cũng chặn pull image đó.",
        "where": "job build · 1m 22s · Critical 0",
        "cap": [
            "Node 5: push lên registry Harbor và chờ quét lỗ hổng. Có CRITICAL thì không bao giờ tới production."
        ],
    },
    {
        "name": "deploy PR",
        "what": "Bot mở PR `deploy:` sửa image tag trong deploy/helm/api/values-prod.yaml.",
        "io": "sha mới  →  PR vào nhánh đã chạy",
        "fail": "Merge PR này chính là bước phê duyệt của con người.",
        "where": "job release-pr · 11s · PR #52",
        "cap": ["Node 6: bot mở PR deploy. Việc merge PR này chính là bước phê duyệt đưa lên production."],
    },
    {
        "name": "Argo CD sync",
        "what": "GitOps: Argo CD theo dõi một nhánh git (app-of-apps root → api), automated, prune + selfHeal.",
        "io": "values-prod.yaml trên nhánh  →  k3s",
        "fail": "Ai sửa tay trên cluster sẽ bị Argo CD đưa về đúng như git.",
        "where": "deploy/argocd · hôm nay: 38 giây sau merge",
        "cap": [
            "Node 7: Argo CD thấy git thay đổi và đồng bộ k3s theo git. Hôm nay: 38 giây sau khi merge, tối đa khoảng 3 phút."
        ],
    },
    {
        "name": "rolling update",
        "what": "maxUnavailable 0: pod cũ vẫn phục vụ đến khi pod mới qua readinessProbe /ready.",
        "io": "pod v cũ  →  pod v mới",
        "fail": "Pod mới lỗi → không nhận traffic, pod cũ vẫn chạy. Rollback = revert PR deploy.",
        "where": "deploy/helm/api/templates/api.yaml",
        "cap": [
            "Node 8: rolling update không gián đoạn. Pod mới lỗi thì pod cũ vẫn phục vụ; rollback chỉ là revert PR."
        ],
    },
]


FLOW = "127.0.0.1:8095/flow · make hub · nhánh demo/live"
RUN = f"{GH}/actions/runs/"
GH_BOX = (0, 270, 1920, 1040)  # GitHub run page: title, jobs graph


def lane_nodes(s: list[dict], lane: str, nodes: list[dict]) -> None:
    for i, n in enumerate(nodes):
        s.append({"kind": "node", "lane": lane, "nodes": nodes, "i": i, "cap": n["cap"]})


def scenes() -> list[dict]:
    """Assets: live/ = recording of 2026-12-15 (timelapse tl/, shots/, *.log); clip/ui/drift as before."""
    s: list[dict] = []
    s.append(
        {
            "kind": "title",
            "title": "MLOps · Vehicle Detection",
            "sub": "Chạy thật end-to-end trên AWS: Terraform → Ansible → CI → CT → CD → giám sát",
            "cap": [
                "Video này chạy thật toàn bộ quy trình trên một môi trường AWS dựng mới hôm nay, 15/12/2026.",
                "Từ hai máy EC2 trống đến model mới phục vụ trên Kubernetes, rồi alert drift kích hoạt CT lần nữa.",
            ],
        }
    )
    s.append(
        {
            "kind": "arch",
            "cap": [
                "Kiến trúc: git là nguồn sự thật. GitHub Actions chạy CI, CT và Build & release; Jenkins chạy CI song song.",
                "MLflow giữ các version model, Harbor giữ image, Argo CD đồng bộ cluster k3s theo git.",
                "Prometheus theo dõi API; khi dữ liệu đầu vào lệch, alert kích hoạt CT. Vòng lặp khép kín.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "Infra",
            "img": "live/tl/f01148.jpg",
            "url": FLOW,
            "cap": [
                "Toàn bộ video quay trang /flow mới của hub: mỗi khối là một node thật, đọc trực tiếp từ Terraform,"
                " Ansible, GitHub, Jenkins, MLflow, Harbor và Argo CD.",
                "Nhãn màu cho biết node chạy ở đâu: máy operator, GitHub runner, máy EC2 ci hay máy EC2 k8s.",
                "Từ trên xuống: Phase 0 hạ tầng, rồi CI, CT và CD. Viền xanh là xong, vàng là đang chạy, đỏ là lỗi.",
            ],
        }
    )
    # ---------------------------------------------------------------- Phase 0
    s.append(
        {
            "kind": "section",
            "lane": "Infra",
            "title": "Phase 0 · Hạ tầng",
            "sub": "Terraform → secrets → Ansible → Argo CD · chạy từ máy operator",
            "cap": ["Phase 0: dựng hạ tầng. Đây là bước làm một lần cho mỗi môi trường, trước mọi pipeline."],
        }
    )
    lane_nodes(s, "Infra", INFRA_NODES)
    s.append(
        {
            "kind": "term",
            "lane": "Infra",
            "src": "live/12_terraform.log",
            "title": "terraform plan → apply (máy operator, 13:23)",
            "cap": [
                "Terraform thật hôm nay: plan chỉ có thêm mới, 15 resource, không sửa hay xoá gì.",
                "apply mất 41 giây. Mỗi máy có Elastic IP, nên domain sslip.io cố định cho TLS Let's Encrypt.",
            ],
        }
    )
    s.append(
        {
            "kind": "term",
            "lane": "Infra",
            "src": "live/13_secrets.log",
            "title": "secrets: SSM Parameter Store + GitHub",
            "cap": [
                "Secret sinh ngẫu nhiên vào SSM. GitHub nhận địa chỉ và tài khoản MLflow, Harbor mới.",
                "Mật khẩu Harbor của robot đi thẳng từ SSM sang GitHub qua pipe, không hiện ra màn hình.",
            ],
        }
    )
    s.append(
        {
            "kind": "timelapse",
            "lane": "Infra",
            "dir": "live/tl",
            "range": (0, 935),
            "box": (0, 0, 1460, 770),
            "url": FLOW,
            "seconds": 24.0,
            "cap": [
                "Ansible chạy qua SSM, không mở SSH: máy ci rồi đến máy k8s. Tua nhanh khoảng 90 phút.",
                "Hai lỗi thật lộ ra khi dựng môi trường mới tinh, và đã được sửa ngay trong repo.",
                "Một: task ghi SSM trên máy operator gọi sudo và thiếu boto3. Hai: user_data cũ chiếm cổng 443 trên máy ci.",
                "Sửa xong, chạy lại từ đúng task bị lỗi. Dịch vụ lần lượt xanh: Harbor, Jenkins, MLflow, Argo CD.",
                "Grafana và API chỉ xanh sau, khi Argo CD triển khai chúng từ git."
                " Khối Ansible k8s còn đỏ vì hub đọc log của lượt lỗi; cảnh sau là recap lượt cuối.",
            ],
        }
    )
    s.append(
        {
            "kind": "term",
            "lane": "Infra",
            "src": "live/09_ansible_summary.log",
            "title": "PLAY RECAP của từng lượt Ansible",
            "cap": [
                "PLAY RECAP từng lượt. Lượt cuối của cả hai máy: failed=0.",
                "Argo CD được trỏ vào nhánh demo/live để cả pipeline chạy thật mà không đụng tới main.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "Infra",
            "img": "live/shots/argocd.png",
            "url": "argocd.44-205-183-123.sslip.io/applications",
            "cap": [
                "Argo CD sau Ansible: app gốc root sinh ra api, monitoring, prometheus và grafana, tất cả theo nhánh demo/live."
            ],
        }
    )
    # ---------------------------------------------------------------- CI
    s.append(
        {
            "kind": "section",
            "lane": "CI",
            "title": "CI · Continuous Integration",
            "sub": "Kiểm mọi thay đổi trước khi merge · GitHub Actions + Jenkins",
            "cap": ["Phần 1: CI. Mục tiêu: không có thay đổi nào được merge mà chưa được kiểm tự động."],
        }
    )
    lane_nodes(s, "CI", CI_NODES)
    s.append(
        {
            "kind": "shot",
            "lane": "CI",
            "img": "live/shots/gh_pr50.png",
            "url": f"{GH}/pull/50",
            "box": (0, 250, 1400, 1150),
            "cap": [
                "Thay đổi hôm nay là dữ liệu: PR #50 chuyển 50 ảnh dự trữ vào test set, đúng như khi có dữ liệu mới về."
            ],
        }
    )
    s.append(
        {
            "kind": "timelapse",
            "lane": "CI",
            "dir": "live/tl",
            "range": (495, 600),
            "section": ("CI", "CI"),
            "url": FLOW,
            "seconds": 16.0,
            "cap": [
                "CI của PR #50 chạy thật: các job song song trên GitHub runner, mỗi step sáng lên khi xong.",
                "Tổng 2 phút 50 giây. train smoke 1 phút 32 giây, build image và Trivy 1 phút 7 giây, ci-ok xanh.",
            ],
        }
    )
    s.append(
        {
            "kind": "timelapse",
            "lane": "CI",
            "dir": "live/tl",
            "range": (750, 795),
            "section": ("Jenkins", "Jenkins"),
            "width": 2588,
            "split": 1170,
            "url": FLOW,
            "seconds": 12.0,
            "cap": [
                "Jenkins chạy cùng các bước trong jenkins/Jenkinsfile.ci, mỗi stage trong một container trên máy ci.",
                "Lint, test, Terraform, build image, Trivy rồi push lên Harbor bằng robot account: 3 phút 26 giây.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CI",
            "img": "live/shots/jenkins_build.png",
            "url": "jenkins.3-208-218-251.sslip.io/job/mlops-ci/1",
            "box": (0, 0, 1920, 900),
            "cap": [
                "Build #1 trên Jenkins xanh ngay lần đầu. Hiện GitHub Actions vẫn là check bắt buộc;"
                " Jenkins là bước đầu của issue #4.",
            ],
        }
    )
    # ---------------------------------------------------------------- CT
    s.append(
        {
            "kind": "section",
            "lane": "CT",
            "title": "CT · Continuous Training",
            "sub": "Dữ liệu đổi → train → đánh giá → gate → release",
            "cap": ["Phần 2: CT. Mục tiêu: model mới chỉ được phát hành khi chứng minh được là đủ tốt."],
        }
    )
    lane_nodes(s, "CT", CT_NODES)
    s.append(
        {
            "kind": "story",
            "cap": [
                "Kịch bản chạy thật hôm nay. Module đang chọn là yolo11n_coco, model nhỏ và nhanh.",
                "Merge PR #50 làm đổi data/manifest.json, và CT tự chạy.",
                "yolo11n_coco chỉ đạt mAP50 0.414 trên test set có ảnh đêm, dưới ngưỡng 0.45. Gate từ chối.",
                "Job retrain tự gọi CT với phương án fallback yolo11s_coco: mAP50 0.547, p95 93 ms. Gate cho qua.",
            ],
        }
    )
    s.append(
        {
            "kind": "timelapse",
            "lane": "CT",
            "dir": "live/tl",
            "range": (930, 1000),
            "section": ("CT", "CT"),
            "width": 2100,
            "height": 900,
            "url": FLOW,
            "seconds": 24.0,
            "cap": [
                "CT chạy thật, nhìn từ trang /flow. Lượt đầu: kiểm MLflow, dựng dữ liệu, train, evaluate, gate.",
                "MLflow ghi yolo11n_coco v1 với tag gate rejected. Job release bị bỏ qua, job retrain chạy.",
                "Lượt thứ hai do retrain gọi: yolo11s_coco v1 qua gate, thành champion.",
                "Bot mở PR #51 để chuyển module. Từ lúc merge dữ liệu đến khi có PR: 4 phút 24 giây.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "live/shots/gh_ct_rejected.png",
            "url": RUN + "49495844826",
            "box": GH_BOX,
            "cap": [
                "Run CT kích hoạt bởi push: gate từ chối, nên retrain chạy còn mở PR release bị bỏ qua. Tổng 1 phút 57 giây."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "live/shots/mlflow_yolo11n.png",
            "url": "mlflow.44-205-183-123.sslip.io · vehicle_yolo11n_coco v1",
            "box": (240, 0, 1920, 720),
            "cap": [
                "Trong MLflow: version bị từ chối vẫn được lưu, kèm lý do, git sha và hash của test set để truy lại sau."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "live/shots/gh_ct_retrain.png",
            "url": RUN + "49496143317",
            "box": GH_BOX,
            "cap": ["Run retrain (workflow_dispatch): gate passed, job mở PR release chạy."],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "live/shots/gh_pr51.png",
            "url": f"{GH}/pull/51",
            "box": (0, 260, 1360, 1300),
            "cap": [
                "PR #51 do bot mở: lý do retrain, bảng metric của model mới. Merge PR này là quyết định của người duyệt.",
            ],
        }
    )
    # ---------------------------------------------------------------- CD
    s.append(
        {
            "kind": "section",
            "lane": "CD",
            "title": "CD · Continuous Delivery (GitOps)",
            "sub": "release.env → image → Harbor → PR deploy → Argo CD → k3s",
            "cap": ["Phần 3: CD. Production luôn chạy đúng thứ mà git mô tả."],
        }
    )
    lane_nodes(s, "CD", CD_NODES)
    s.append(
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
            "seconds": 22.0,
            "cap": [
                "Merge PR #51 lúc 15:24:50, Build & release bắt đầu ngay: đọc release.env, tải đúng v1 từ MLflow, build, smoke test.",
                "Image lên Harbor, Trivy quét: Critical 0. Bot mở PR deploy #52 sửa values-prod.yaml.",
                "Merge PR #52 lúc 15:29:39. Argo CD đồng bộ sau 38 giây, rolling update.",
                "15:30:31: /ready báo vehicle_yolo11s_coco v1. Từ merge dữ liệu đến model mới live: 13 phút 24 giây.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CD",
            "img": "live/shots/gh_build.png",
            "url": RUN + "49497090681",
            "box": GH_BOX,
            "cap": [
                "Run Build & release: đọc release.env 5 giây, build + test + Harbor 1 phút 22 giây, mở PR 11 giây."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CD",
            "img": "live/shots/harbor.png",
            "url": "harbor.3-208-218-251.sslip.io · mlops/api",
            "box": (290, 110, 1920, 600),
            "cap": [
                "Harbor: image tag là git sha 1b0f516, đã quét Trivy. Dòng dưới là image Jenkins đẩy lên lúc 15:02.",
                "Có CVE CRITICAL thì project mlops chặn pull, nên image đó không bao giờ tới cluster.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CD",
            "img": "live/shots/gh_pr52_files.png",
            "url": f"{GH}/pull/52/files",
            "box": (0, 250, 1920, 1100),
            "cap": [
                "PR #52 chỉ đổi tag, digest, module và version trong values-prod.yaml. Rollback = revert PR này."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CD",
            "img": "live/shots/argocd_api.png",
            "url": "argocd.44-205-183-123.sslip.io/applications/argocd/api",
            "cap": [
                "Argo CD: app api Synced với demo/live, commit của PR #52. ReplicaSet mới rev 2 chạy, rev 1 đã thu về 0.",
            ],
        }
    )
    s.append(
        {
            "kind": "term",
            "lane": "CD",
            "src": "live/11_api.log",
            "title": "API thật trên k3s · https://api.44-205-183-123.sslip.io",
            "cap": [
                "Gọi API thật: /ready đúng module và version. Ảnh test có 8 xe được gán nhãn: model tìm ra 6 car và 1 truck.",
                "Thiếu API key thì bị từ chối với mã 401.",
            ],
        }
    )
    # ---------------------------------------------------------------- Serving + monitoring
    s.append(
        {
            "kind": "section",
            "lane": "Serving",
            "title": "Serving · nhận diện trên video thật",
            "sub": "Clip giao thông 4K của StraMS (YouTube), mỗi frame qua POST /predict",
            "cap": ["Phần 4: model đang phục vụ. Mỗi frame của clip giao thông được gửi tới API /predict."],
        }
    )
    s.append(
        {
            "kind": "clip",
            "lane": "Serving",
            "start": 5.0,
            "seconds": 20.0,
            "cap": [
                "Kết quả thật của image serving: khung màu theo loại xe, kèm độ tin cậy.",
                "Mỗi request ghi metric cho Prometheus: độ trễ, số xe theo lớp, độ sáng và độ nét của ảnh.",
            ],
        }
    )
    s.append(
        {
            "kind": "ui",
            "lane": "Serving",
            "cap": [
                "Trang /demo: chọn ảnh hoặc video, trang gửi từng frame tới API và vẽ kết quả.",
                "Bảng bên phải: số xe theo lớp, độ tin cậy, độ trễ và biểu đồ 60 frame gần nhất.",
                "Nút Night, Blur, Noise làm xấu ảnh ngay trên trình duyệt để mô phỏng camera ban đêm hoặc bị mờ.",
                "Bản quay này dùng cùng image, chạy trên máy local để hình mượt.",
            ],
        }
    )
    s.append(
        {
            "kind": "drift",
            "lane": "Monitoring",
            "cap": [
                "Cùng 12 giây video, ba điều kiện đầu vào: bình thường, ban đêm, bị mờ. Số xe nhận diện giảm rõ rệt.",
                "Không có nhãn thật ở production, nên độ sáng và độ nét đầu vào là tín hiệu drift.",
            ],
        }
    )
    s.append(
        {
            "kind": "term",
            "lane": "Monitoring",
            "src": "live/10_drift.log",
            "title": "drift thật trên API k3s",
            "cap": [
                "Gửi 90 ảnh tối vào API thật. Độ sáng trung bình 0.05, 39% ảnh không tìm được xe nào.",
                "Sau 2 phút, InputDriftDark và InputDriftBlurry firing. Alertmanager gửi tới dispatcher.",
                "Dispatcher cần một GitHub token để gọi repository_dispatch, mà lab này chưa cấu hình, nên nó chỉ ghi log.",
                "repository_dispatch luôn chạy trên main, nên ở nhánh demo, ta gửi cùng yêu cầu bằng workflow_dispatch.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "Monitoring",
            "img": "live/shots/grafana.png",
            "url": "grafana.44-205-183-123.sslip.io · MLOps - inference overview",
            "cap": [
                "Grafana: lượng request tăng, độ sáng và độ nét tụt sát 0, tỉ lệ ảnh không phát hiện được xe khoảng 40%.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "Monitoring",
            "img": "live/shots/grafana_alerts.png",
            "url": "grafana.44-205-183-123.sslip.io/alerting",
            "box": (380, 60, 1920, 640),
            "cap": ["Hai alert drift đang firing, định nghĩa trong deploy/monitoring, cùng repo với code."],
        }
    )
    s.append(
        {
            "kind": "timelapse",
            "lane": "CT",
            "dir": "live/tl",
            "range": (1080, 1150),
            "section": ("CT", "CT"),
            "width": 2100,
            "height": 900,
            "url": FLOW,
            "seconds": 14.0,
            "cap": [
                "CT chạy lại vì drift: yolo11s_coco v2, so với champion v1, không tụt metric, nên qua gate.",
                "Bot mở PR #53. Registry đã có champion v2, nhưng production vẫn chạy v1 cho tới khi người duyệt merge.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "live/shots/gh_pr53.png",
            "url": f"{GH}/pull/53",
            "box": (0, 260, 1360, 1300),
            "cap": [
                "PR #53 ghi lý do: alert drift. Model COCO-pretrained không học thêm nên metric giữ nguyên;"
                " module fine-tune sẽ học từ dữ liệu mới.",
            ],
        }
    )
    s.append(
        {
            "kind": "loop",
            "cap": [
                "Vòng lặp đã chạy thật: dữ liệu → CI → CT → gate → CD → giám sát → drift → CT.",
                "Mọi quyết định đều để lại dấu vết: PR trong git, version trong MLflow, image trong Harbor, sync trong Argo CD.",
            ],
        }
    )
    s.append(
        {
            "kind": "credits",
            "cap": ["Cảm ơn đã theo dõi. Mã nguồn, issue #48 và PR #49 nằm trên GitHub."],
        }
    )
    return s
