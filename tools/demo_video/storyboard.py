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
        "where": "job quality · 1m 07s trên PR #49",
        "cap": [
            "Node 1: lint và test. Contract test bảo đảm mọi module model đều trả cùng một định dạng JSON cho API.",
        ],
    },
    {
        "name": "train smoke",
        "what": "Dựng dataset tí hon (20 ảnh) từ manifest, chạy cả pipeline CT 1 epoch với MLflow local.",
        "io": "data/manifest.json  →  model.onnx + run MLflow tạm",
        "fail": "Code train / export / evaluate / register gãy thì biết ngay trong PR, không đợi CT thật.",
        "where": "job train-smoke · 1m 27s",
        "cap": [
            "Node 2: train smoke. Chạy thử toàn bộ code CT trên 20 ảnh, 1 epoch, để lỗi pipeline lộ ra ngay trong PR.",
        ],
    },
    {
        "name": "image + integration + Trivy",
        "what": "Build image serving (FastAPI + ONNX Runtime, không torch), chạy container, gọi /ready và /predict thật.",
        "io": "Dockerfile + model test  →  image đã kiểm",
        "fail": "Trivy thấy CVE CRITICAL → đỏ, đúng chính sách Harbor (Harbor cũng chặn pull).",
        "where": "job image · 1m 17s",
        "cap": [
            "Node 3: build image và test tích hợp trên container thật, rồi Trivy quét lỗ hổng: có CRITICAL là dừng.",
        ],
    },
    {
        "name": "terraform validate",
        "what": "terraform fmt -check và validate cho toàn bộ infra/ (cả infra/demo-vm mới).",
        "io": "*.tf  →  cấu hình hợp lệ",
        "fail": "Hạ tầng sai cú pháp không vào được main.",
        "where": "job terraform · 17s",
        "cap": ["Node 4: hạ tầng cũng là code, nên Terraform được format và validate như mọi file khác."],
    },
    {
        "name": "gitleaks",
        "what": "Quét secret trên toàn bộ lịch sử git.",
        "io": "git history  →  không có secret",
        "fail": "Lộ key / mật khẩu → đỏ. .env, state, dataset, weights không bao giờ được commit.",
        "where": "job secrets · 7s",
        "cap": ["Node 5: gitleaks quét secret trên toàn bộ lịch sử, chặn việc lỡ commit key hay mật khẩu."],
    },
    {
        "name": "ci-ok",
        "what": "Job tổng hợp: xanh khi mọi job trên xanh. Là check bắt buộc của branch protection.",
        "io": "kết quả 5 job  →  ci-ok",
        "fail": "Thiếu ci-ok xanh thì nút merge bị khoá. Merge kiểu squash.",
        "where": "job ci-ok · 4s",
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
        "where": "job mlflow-alive · 4s",
        "cap": ["Node 1: kiểm tra MLflow còn sống. Run theo lịch ngày 14/12 dừng đúng ở đây vì lab đã tắt."],
    },
    {
        "name": "build dataset",
        "what": "Tải ảnh COCO theo manifest (id, hash, bbox), chia train / val / test. Không commit ảnh.",
        "io": "data/manifest.json  →  350 train · 75 val · 175 test",
        "fail": "Hash ảnh không khớp → dừng: dataset luôn tái lập được từ git.",
        "where": "ml/data/make_dataset.py",
        "cap": [
            "Node 2: dựng dataset từ manifest trong git. Cùng commit thì cùng dữ liệu: 350 train, 75 val, 175 test."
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
        "cap": ["Node 6: evaluate trên 175 ảnh test: độ chính xác mAP50 và độ trễ p95."],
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
        "what": "Merge vào main thay đổi deploy/release.env (model mới) hoặc code serving (app/, modules/, Dockerfile).",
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
        "where": "job plan · 5s",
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
        "where": "job build · 1m 13s",
        "cap": [
            "Node 5: push lên registry Harbor và chờ quét lỗ hổng. Có CRITICAL thì không bao giờ tới production."
        ],
    },
    {
        "name": "deploy PR",
        "what": "Bot mở PR `deploy:` sửa image tag trong deploy/helm/api/values-prod.yaml.",
        "io": "sha mới  →  PR vào main",
        "fail": "Merge PR này chính là bước phê duyệt của con người.",
        "where": "job release-pr · 9s",
        "cap": ["Node 6: bot mở PR deploy. Việc merge PR này chính là bước phê duyệt đưa lên production."],
    },
    {
        "name": "Argo CD sync",
        "what": "GitOps: Argo CD theo dõi main (app-of-apps root → api), automated, prune + selfHeal.",
        "io": "values-prod.yaml trên main  →  k3s",
        "fail": "Ai sửa tay trên cluster sẽ bị Argo CD đưa về đúng như git.",
        "where": "deploy/argocd · đồng bộ trong ~3 phút",
        "cap": ["Node 7: Argo CD thấy main thay đổi và đồng bộ cluster k3s theo git, khoảng 3 phút."],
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


def scenes() -> list[dict]:
    s: list[dict] = []
    s.append(
        {
            "kind": "title",
            "title": "MLOps · Vehicle Detection",
            "sub": "Demo từng bước: CI · CT · CD · Serving · Monitoring",
            "cap": [
                "Video này đi qua toàn bộ quy trình đưa một model nhận diện phương tiện từ code lên production.",
                "Mỗi pipeline được giải thích theo từng node: chạy gì, đầu vào, đầu ra, và lỗi thì điều gì xảy ra.",
            ],
        }
    )
    s.append(
        {
            "kind": "arch",
            "cap": [
                "Kiến trúc: git là nguồn sự thật. GitHub Actions chạy CI, CT và Build & release.",
                "MLflow giữ các version model, Harbor giữ image, Argo CD đồng bộ cluster k3s theo git.",
                "Prometheus theo dõi API; khi dữ liệu đầu vào lệch (drift), alert kích hoạt CT. Vòng lặp khép kín.",
            ],
        }
    )
    # CI
    s.append(
        {
            "kind": "section",
            "lane": "CI",
            "title": "CI · Continuous Integration",
            "sub": "Kiểm mọi thay đổi trước khi vào main",
            "cap": ["Phần 1: CI. Mục tiêu: không có thay đổi nào vào main mà chưa được kiểm tự động."],
        }
    )
    for i, n in enumerate(CI_NODES):
        s.append({"kind": "node", "lane": "CI", "nodes": CI_NODES, "i": i, "cap": n["cap"]})
    s.append(
        {
            "kind": "shot",
            "lane": "CI",
            "img": "shots/ci_run.png",
            "url": f"{GH}/actions/runs/49463203510",
            "cap": [
                "Run CI thật trên PR #49 của chính video này: cả 6 job đều xanh.",
                "Các job độc lập chạy song song; build image chỉ chạy sau khi train smoke qua.",
                "ci-ok xanh là điều kiện bắt buộc để nút merge của PR được mở.",
            ],
            "box": (0, 270, 1900, 1250),
        }
    )
    # CT
    s.append(
        {
            "kind": "section",
            "lane": "CT",
            "title": "CT · Continuous Training",
            "sub": "Dữ liệu đổi → train → đánh giá → gate → release",
            "cap": ["Phần 2: CT. Mục tiêu: model mới chỉ được phát hành khi chứng minh được là đủ tốt."],
        }
    )
    for i, n in enumerate(CT_NODES):
        s.append({"kind": "node", "lane": "CT", "nodes": CT_NODES, "i": i, "cap": n["cap"]})
    s.append(
        {
            "kind": "term",
            "lane": "CT",
            "src": "ct",
            "title": "CT chạy lại hôm nay (máy local, MLflow sqlite)",
            "cap": [
                "Chạy lại CT hôm nay cho module đang phát hành: mAP50 0.525, p95 174 ms trên CPU laptop.",
                "Kết quả: gate passed. Version 1 được gắn alias champion.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "shots/mlflow_model.png",
            "url": "MLflow · Model registry",
            "box": (240, 0, 1500, 650),
            "cap": [
                "Trong MLflow registry: version 1 mang alias challenger và champion, tag gate: passed,"
                " kèm git sha và hash của test set."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "shots/mlflow_run.png",
            "url": "MLflow · CT run",
            "box": (240, 0, 1920, 1080),
            "cap": ["Run của CT lưu toàn bộ metric và tham số, nên mọi version đều truy ngược được."],
        }
    )
    s.append(
        {
            "kind": "story",
            "cap": [
                "Kịch bản thật ngày 12/12: thêm 50 ảnh ban đêm vào test set qua PR #41.",
                "CT đánh giá model đang chạy: mAP50 tụt còn 0.396, dưới ngưỡng 0.45. Gate từ chối, production không bị đụng tới.",
                "Job retrain lập tức chạy CT với module fallback yolo11s: mAP50 0.525, p95 63 ms. Gate cho qua.",
                "Bot mở PR #42 để chuyển sang model mới, kèm bảng metric để người duyệt xem trước khi merge.",
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "shots/pr41.png",
            "url": f"{GH}/pull/41",
            "box": (0, 280, 1400, 1180),
            "cap": [
                "PR #41: 50 ảnh mới chuyển từ pool dự trữ vào data/manifest.json. Manifest đổi trên main sẽ kích hoạt CT."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "shots/ct_rejected.png",
            "url": f"{GH}/actions/runs/48980371072",
            "box": (0, 260, 1920, 1180),
            "cap": [
                "Run CT sau PR #41: gate từ chối, nên job retrain chạy còn job release PR bị bỏ qua. Tổng 1 phút 40 giây."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "shots/ct_retrain.png",
            "url": f"{GH}/actions/runs/48980522661",
            "box": (0, 260, 1920, 1180),
            "cap": ["Run retrain bắt đầu ngay sau đó: gate passed, job mở PR release chạy."],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CT",
            "img": "shots/pr42.png",
            "url": f"{GH}/pull/42",
            "box": (0, 270, 1380, 1340),
            "cap": [
                "PR #42 do bot mở: ghi rõ lý do (v6 bị từ chối, map50 0.3962 < 0.45) và bảng metric của model mới.",
                "Merge PR này nghĩa là người duyệt đồng ý phát hành model.",
            ],
        }
    )
    # CD
    s.append(
        {
            "kind": "section",
            "lane": "CD",
            "title": "CD · Continuous Delivery (GitOps)",
            "sub": "release.env → image → Harbor → PR deploy → Argo CD → k3s",
            "cap": ["Phần 3: CD. Production luôn chạy đúng thứ mà git trên main mô tả."],
        }
    )
    for i, n in enumerate(CD_NODES):
        s.append({"kind": "node", "lane": "CD", "nodes": CD_NODES, "i": i, "cap": n["cap"]})
    s.append(
        {
            "kind": "shot",
            "lane": "CD",
            "img": "shots/build_release.png",
            "url": f"{GH}/actions/runs/48981091845",
            "box": (0, 260, 1920, 1250),
            "cap": [
                "Build & release thật sau khi merge PR #42: plan 5 giây, build + test + Harbor 1 phút 13 giây, mở PR 9 giây."
            ],
        }
    )
    s.append(
        {
            "kind": "shot",
            "lane": "CD",
            "img": "shots/pr43_files.png",
            "url": f"{GH}/pull/43/files",
            "box": (0, 280, 1920, 1080),
            "cap": [
                "PR #43 chỉ đổi image tag trong values-prod.yaml. Merge xong, Argo CD tự rollout lên k3s."
            ],
        }
    )
    s.append(
        {
            "kind": "term",
            "lane": "CD",
            "src": "cd",
            "title": "CD hôm nay: build → ECR → máy ảo EC2 (live)",
            "cap": [
                "Hôm nay platform của nhóm đang tắt, nên CD được chạy thật lên một máy ảo EC2 dựng bằng Terraform.",
                "Build image, push lên ECR, máy ảo tự kéo image và restart. Sau 40 giây, /ready báo model sẵn sàng.",
            ],
        }
    )
    # Serving + monitoring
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
            "seconds": 24.0,
            "cap": [
                "Đây là kết quả thật của image vừa deploy: khung màu theo loại xe, kèm độ tin cậy.",
                "Mỗi request ghi metric cho Prometheus: độ trễ, số xe theo lớp, độ tin cậy, độ sáng và độ nét của ảnh.",
                "Không có nhãn thật ở production, nên độ sáng và độ nét đầu vào là tín hiệu drift gián tiếp.",
            ],
        }
    )
    s.append(
        {
            "kind": "ui",
            "lane": "Serving",
            "cap": [
                "Giao diện /demo mới: chọn ảnh hoặc video, trang gửi từng frame tới API và vẽ kết quả.",
                "Bảng bên phải: số xe theo lớp, độ tin cậy, độ trễ model, số lượt gửi mỗi giây và biểu đồ 60 frame gần nhất.",
                "Nút Night, Blur, Noise làm xấu ảnh ngay trên trình duyệt để mô phỏng camera ban đêm hoặc bị mờ.",
                "Bản quay này chạy với cùng image đã deploy lên EC2, trên máy local để hình mượt.",
            ],
        }
    )
    s.append(
        {
            "kind": "drift",
            "lane": "Monitoring",
            "cap": [
                "Cùng 12 giây video, ba điều kiện đầu vào: bình thường, ban đêm, bị mờ.",
                "Số xe nhận diện được giảm rõ rệt. API ghi độ sáng và độ nét của từng ảnh vào Prometheus.",
                "Độ sáng trung bình dưới 0.25 hoặc độ nét dưới 3 trong 2 phút sẽ kích hoạt InputDriftDark hoặc InputDriftBlurry.",
            ],
        }
    )
    s.append(
        {
            "kind": "loop",
            "cap": [
                "Alertmanager gửi alert tới dispatcher, dispatcher gọi GitHub repository_dispatch kiểu drift.",
                "CT chạy lại, gate quyết định, CD phát hành. Vòng lặp MLOps khép kín, và mọi bước đều để lại dấu vết trong git.",
            ],
        }
    )
    s.append(
        {
            "kind": "credits",
            "cap": [
                "Cảm ơn đã theo dõi. Mã nguồn, issue #48 và PR #49 nằm trên GitHub.",
            ],
        }
    )
    return s
