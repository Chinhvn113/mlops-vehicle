# PLAN: Nền tảng MLOps (CI/CD/CT) trên AWS Academy, demo phát hiện xe bằng YOLO11n

Trọng tâm là **quy trình**. AI module chỉ là phần cắm vào và phải thay được mà không sửa API, hạ tầng hay pipeline.

> **Bản 2 (08/12/2026).** Đổi stack theo yêu cầu của thầy: Jenkins, Harbor, k3s, Helm, ArgoCD, Ansible thay cho GitHub Actions, GHCR, Docker Compose và script khởi tạo máy. Lý do và phần giữ lại / bỏ đi: `docs/DECISIONS.md`, issue #16. Bản 1 nằm trong lịch sử git.

## 0. Luật cho coding agent

1. Tự làm toàn bộ: kiểm tra và cài công cụ, viết code, test, tạo hạ tầng, deploy. Làm tuần tự theo phase, đạt "Nghiệm thu" mới đi tiếp, đánh dấu `[x]`.
2. Cài công cụ còn thiếu theo đúng hệ điều hành (winget / brew / apt), dùng nguồn chính thức, kiểm tra bằng `--version`.
3. Chỉ dừng khi:
   - cần người dùng đăng nhập, Start Lab, dán credential, nhập mật khẩu admin, khởi động lại máy;
   - trước mỗi `terraform apply` làm **thêm** tài nguyên tốn tiền (đưa plan và chi phí để duyệt);
   - trước mọi thao tác `destroy`, xóa dữ liệu hoặc thay thế tài nguyên đang có dữ liệu.
4. Không commit secret, `.env`, dataset, weights. Không in credential ra log.
5. Ghi quyết định và lỗi gặp phải vào `docs/DECISIONS.md`. Không bịa số liệu.
6. Pin version dependency, image, Helm chart, Ansible collection, plugin Jenkins. Tra tài liệu hiện hành trước khi dùng cú pháp.
7. Làm việc qua issue → nhánh `<type>/<issue>-<slug>` → PR (xem `CONTRIBUTING.md`). `main` được bảo vệ.

## 1. Người dùng phải tự làm

- [x] Đăng ký Canvas, vào Learner Lab, Start Lab, dán credential vào `~/.aws/credentials` (làm lại mỗi phiên).
- [x] Tạo repo GitHub **public** (AGPL-3.0 vì dùng Ultralytics): `Chinhvn113/mlops-vehicle`.
- [x] Mời thành viên làm collaborator (mankhoitran, MINHMHNIM) rồi assign issue.
- [ ] Xác nhận với thầy (xem mục 9).
- [ ] Tạo token GitHub cho Jenkins (fine-grained PAT, chỉ repo này: Contents + Pull requests read/write, Commit statuses read/write) khi tới Phase 2/3.

## 2. Ràng buộc AWS Academy Learner Lab

- Region `us-east-1`. Tối đa loại `large`. EBS gp2/gp3 ≤ 100 GB. Tối đa 9 instance, 32 vCPU.
- Không tạo IAM role/user/OIDC. EC2 dùng `LabInstanceProfile` (role `LabRole`).
- Credential tạm theo phiên, GitHub và Jenkins **không giữ** AWS credential (dùng instance profile).
- Phiên hết hạn thì EC2 bị stop: mọi service phải tự chạy lại khi Start Lab.
- SCP của lab **chặn `s3:GetBucketObjectLockConfiguration`** → bucket S3 tạo bằng `scripts/create_bucket.sh`, Terraform để `create_bucket = false`.
- Dừng EC2 khi không dùng. Hai máy tốn gấp đôi một máy. Sao lưu về máy trước khi khóa học kết thúc.

## 2b. Trạng thái lab và cách agent kết nối

- Agent chạy trên **máy của người dùng**. Credential do người dùng dán vào `~/.aws/credentials`; agent không in, không commit.
- Đầu mỗi phiên, agent chạy `aws sts get-caller-identity --region us-east-1`. Lỗi hết hạn thì DỪNG và nhờ người dùng Start Lab.
- Truy cập máy: **SSM Session Manager**, không mở cổng 22. Ansible chạy qua SSM (`community.aws.aws_ssm`, dùng bucket S3 để chuyển file).
- `docs/lab-readme.md` giữ ở máy (không redistribute), agent làm theo file đó nếu khác plan.

## 3. Stack

| Việc | Công cụ | Chạy ở |
|---|---|---|
| IaC | Terraform (VPC, SG, 2 EC2, 2 EIP, S3) | máy local |
| Cấu hình máy | Ansible (Docker, k3s, Jenkins, Harbor, Caddy) | máy local → SSM |
| CI, CT, build image | Jenkins (Jenkinsfile trong repo, multibranch + webhook GitHub) | EC2-1 |
| Registry + quét image | Harbor (Trivy tích hợp, chặn image có lỗ hổng nghiêm trọng) | EC2-1 |
| Chạy ứng dụng | k3s (readiness probe, rolling update, tự khởi động lại) | EC2-2 |
| Đóng gói cấu hình | Helm chart `deploy/helm/` (API, MLflow, giám sát) | Git |
| CD | ArgoCD (GitOps, đồng bộ k3s theo nhánh `main`) | EC2-2 |
| Tracking, registry model | MLflow (SQLite trên PVC, artifact trên S3), alias `champion` / `challenger` | EC2-2 |
| Giám sát | Prometheus + Alertmanager + Grafana | EC2-2 |
| HTTPS | Caddy (EC2-1), Traefik + cert-manager (k3s); tên miền `*.<eip>.sslip.io` | |
| Model | YOLO11n, serving bằng ONNX Runtime CPU, FastAPI | EC2-2 |
| Portal local | Gom link dashboard, predict trên video và tập test, đọc trạng thái Jenkins + ArgoCD | máy local |

Chỉ tìm hiểu, không cài: **Flux** (cùng vai trò ArgoCD; so sánh trong báo cáo). Không dùng SageMaker.

```
git push / PR ─> Jenkins CI (lint, test, contract, train smoke, helm lint, build, integration test) ─> status trên PR
data/params/lịch/drift ─> Jenkins CT (dựng data, train, evaluate, gate) ─> MLflow ─> S3
model đạt gate hoặc code serving đổi trên main ─> Jenkins build image (model bake sẵn) ─> Harbor (quét)
  ─> Jenkins mở PR đổi image tag + MODEL_VERSION trong deploy/helm/api/values-prod.yaml ─> người duyệt merge
ArgoCD thấy main đổi ─> sync k3s (rolling update) ─> quay lui = revert commit
API ─> Prometheus ─> Grafana ─> Alertmanager (drift) ─> webhook Jenkins CT (có cooldown)
```

| Máy | Chạy gì | Ước lượng (đo lại khi chạy thật) |
|---|---|---|
| EC2-1 `t3.large`, 40 GB | Jenkins (controller + CT: evaluate/gate, không train mặc định), Harbor, Caddy | Harbor ~2–3 GB RAM; image ~10 GB |
| EC2-2 `t3.large`, 40 GB | k3s: API, ArgoCD, MLflow, Prometheus, Alertmanager, Grafana | ~4–5 GB RAM |

## 4. Dataset giả lập (đã xong, giữ nguyên)

- COCO val2017, 5 lớp `bicycle, car, motorcycle, bus, truck`; `data/manifest.json` (ID, split, sha256, nhãn YOLO), 350/75/75; `data/pool.json` 4 lô × 50 ảnh để giả lập dữ liệu mới (`make_dataset add-batch`).
- CT dựng lại dataset không cần AWS credential. Test set cố định. CI dùng tập 20 ảnh.

## 5. Hợp đồng AI module (đã xong, giữ nguyên)

`modules/base.py`; mỗi module có `module.yaml`, `train.py`, `evaluate.py`, `export.py`, `predictor.py`, `testing.py`. JSON chuẩn `{module, model_version, detections:[{label, confidence, bbox}], latency_ms}`. Contract test chạy cho mọi module; module `dummy` chứng minh thay module không sửa lõi. Champion/challenger chỉ so khi cùng task và cùng test set.

## 6. Cấu trúc repo

```
app/  modules/  ml/  tests/  data/
infra/                 Terraform (2 máy)
ansible/               inventory (aws_ssm), roles: common, k3s, jenkins, harbor, caddy
deploy/helm/           chart: api, mlflow, monitoring (+ values-prod.yaml)
deploy/argocd/         Application (app-of-apps)
jenkins/               Jenkinsfile.ci, Jenkinsfile.ct, Jenkinsfile.release, JCasC, plugins.txt
portal/                portal local
scripts/  docs/
```

Bỏ dần sau khi stack mới chạy (giữ tới lúc thay thế xong để không có khoảng trống bảo vệ): `.github/workflows/*`, GHCR, `deploy/compose.prod.yaml`, `deploy/deploy.sh` + systemd timer, `infra/user_data.sh.tftpl`.

## 7. Các phase

### Phase 0: Chuẩn bị máy (mở lại #2)
- [x] `scripts/setup.ps1` / `setup.sh`: Git, Python 3.11, Docker, AWS CLI v2, Session Manager plugin, Terraform, GitHub CLI, make.
- [x] Khung repo, ruff, pytest, `.gitignore`, `.gitattributes`.
- [x] Thêm kubectl, Helm; Ansible (Linux/macOS: pip trong venv riêng; Windows: chạy bằng image Docker pin sẵn qua `scripts/ansible.ps1`), collection `amazon.aws`, `community.aws`, `kubernetes.core` pin version.
- [x] `make lint` thêm `helm lint` và `ansible-lint` (khi có chart / role).

**Nghiệm thu:** script chạy lại lần hai không lỗi; `kubectl version --client`, `helm version`, `ansible --version` chạy được; `make lint test` pass.

### Phase 1: AI module và API (local) (mở lại #3 cho portal)
- [x] Dataset, module `vehicle_yolo11n` + `dummy`, contract test.
- [x] FastAPI `/predict` `/health` `/ready` `/metrics`, trang upload, giới hạn 5 MB, API key.
- [x] Dockerfile non-root, không có torch.
- [x] Baseline local (mAP50 0.366, p95 39.7 ms), ngưỡng gate.
- [x] Module mặc định `vehicle_yolo11n_coco` (#19): YOLO11n pretrained COCO, **không train**, export cắt còn 5 lớp ngay trong ONNX; mAP50 0.538, p95 38.2 ms (2 thread, CPU). Không quantize: INT8 toàn model mất độ chính xác (mAP50 0.07), INT8 giữ head FP32 không nhanh hơn. Module fine-tune `vehicle_yolo11n` giữ lại, tùy chọn.
- [ ] **Portal local** `portal/`: link Grafana / MLflow / Jenkins / Harbor / ArgoCD; predict trên **video** (tách frame, vẽ box, xuất video) và trên **tập test** (bảng kết quả, mAP); hiển thị trạng thái build Jenkins và trạng thái sync ArgoCD (qua API, token chỉ đọc lưu ở `.env`).

**Nghiệm thu:** `make up` rồi `/predict` đúng; `ACTIVE_MODULE=dummy` vẫn chạy; portal chạy local, predict được 1 video ngắn và tập test.

### Phase 2: CI trên Jenkins (mở lại #4)
- [x] (tạm thời) GitHub Actions `ci.yml` + bảo vệ `main` với check `ci-ok`, PR cố ý làm hỏng bị chặn (#1).
- [ ] `jenkins/Jenkinsfile.ci` (multibranch, chạy trong container agent): ruff, pytest, contract test, train smoke 1 epoch, `terraform validate`, `helm lint` + `helm template`, build image, integration test, Trivy, gitleaks.
- [ ] Jenkins báo commit status `jenkins/ci` lên PR (GitHub Branch Source), webhook GitHub → Jenkins.
- [ ] Đổi required check của `main` từ `ci-ok` sang `jenkins/ci`, **sau đó** xóa `.github/workflows/ci.yml`.

**Nghiệm thu:** PR cố ý làm hỏng bị Jenkins chặn (required check `jenkins/ci` đỏ, merge BLOCKED).
*Phụ thuộc Phase 3 (cần Jenkins chạy).*

### Phase 3: AWS + Ansible
- [x] Kiểm tra quyền EC2, S3, SSM; ghi lại. Bucket S3 bằng CLI.
- [x] (bản 1) 1 EC2 + Compose + Caddy + MLflow HTTPS; stop/start tự lên (52 s). Dùng lại VPC, SG, EIP, bucket.
- [x] Terraform: 2 EC2 (`ci`, `k8s`) + 2 EIP; SG chỉ mở 80/443, không 22; IMDSv2 hop 2. `user_data` chỉ còn tối thiểu (SSM agent có sẵn trên AL2023).
- [x] Ansible (qua SSM): role `common` (swap, journald), `docker`, `k3s` (pin version, Traefik), `jenkins` (image pin + JCasC + `plugins.txt` pin, kèm Caddy HTTPS cho `jenkins.`/`harbor.`), `harbor` (online installer pin, project `mlops` chặn CRITICAL + `platform`, robot account), `images`, `platform`, `mlflow`.
- [x] k3s: cert-manager (Let's Encrypt), ArgoCD (Helm, pin). App-of-apps trỏ `deploy/argocd/` làm ở Phase 5 (khi có chart `api`).
- [x] Secrets: SSM Parameter Store → Ansible tạo Kubernetes Secret / Jenkins credentials / k3s registry auth. Không commit.
- [x] MLflow trên k3s (chart `deploy/helm/mlflow`), tự khôi phục từ S3 khi volume trống; backup DB lên S3 hằng ngày (CronJob).

**Nghiệm thu:** Jenkins, Harbor, ArgoCD, MLflow, Grafana mở được qua HTTPS; stop/start 2 máy thì mọi service tự lên; chạy Ansible lần hai không thay đổi gì (idempotent).
**Kết quả (2026-12-10):** đạt, trừ Grafana (chuyển sang Phase 6). Stop/start 2 máy: mọi service tự lên sau khi thêm `harbor.service` (xem DECISIONS). Ansible lần hai: `changed=0` cả 2 máy.

### Phase 4: CT trên Jenkins
- [ ] `jenkins/Jenkinsfile.ct`: kích hoạt bởi đổi manifest/params/module (webhook), cron hằng tuần, chạy tay, webhook drift (Generic Webhook Trigger, có token).
- [ ] Các bước (giữ `ml/pipeline/ct.py`): MLflow sống → dựng data → validate → train (bỏ qua với module pretrained) → evaluate → export → đăng ký `challenger` → gate → `champion`.
- [ ] Train thật (module fine-tune, tùy chọn) **không** chạy trên EC2 mặc định: chạy trên laptop (`make train`, ~11 phút CPU) hoặc Jenkins agent tạm; kết quả chỉ trao qua MLflow (model version), Jenkins release bake model đó vào image. EC2 không cần GPU.
- [ ] Đạt gate → kích hoạt release (Phase 5). EC2-2 (MLflow) tắt thì dừng sớm với thông báo rõ.

**Nghiệm thu:** thêm lô dữ liệu → PR release model mới tự xuất hiện; model kém bị loại.

### Phase 5: CD với Harbor + Helm + ArgoCD
- [x] Helm chart `deploy/helm/api` (Deployment, Service, Ingress, readiness/liveness `/ready` `/health`, rolling update `maxUnavailable: 0`, resources), `mlflow`, `monitoring`; `values-prod.yaml` giữ `image.tag`, `activeModule`, `modelVersion`.
- [ ] `jenkins/Jenkinsfile.release` (tạm thời: `build-release.yml` trên GitHub Actions làm đúng các bước này, đã chạy thật 2026-12-10): khi `main` đổi code serving hoặc CT đạt gate → tải đúng model version từ MLflow → build → integration test → push Harbor (tag = git SHA) → chờ Harbor quét → mở PR đổi `values-prod.yaml`.
- [x] ArgoCD Application theo dõi `main`, auto-sync + self-heal; readiness probe hỏng → rollout không tiến, bản cũ vẫn phục vụ. (App-of-apps `deploy/argocd`; đã thử image hỏng và rollback bằng revert.)

**Nghiệm thu:** merge PR release → ArgoCD tự deploy; image hỏng → rollout dừng, bản cũ vẫn chạy; revert PR → quay về model cũ.

### Phase 6: Monitoring (#8, #13)
- [x] Prometheus + Alertmanager + Grafana trên k3s (Helm, pin), scrape API qua annotation; dashboard (đã có `scripts/gen_dashboard.py`) qua ConfigMap.
- [ ] Alert API down, lỗi cao, disk đầy; drift (tín hiệu gián tiếp) → webhook Jenkins CT, cooldown để không train lặp.
- [x] Script sinh traffic / drift `scripts/drift_demo.py` (PR #15).

**Nghiệm thu:** gửi ảnh tối/mờ hàng loạt → alert → Jenkins CT chạy.

**Kết quả (2026-12-12):** đạt phần monitoring: ảnh tối → `InputDriftDark` firing sau ~5 phút → dispatcher nhận alert. Chưa kích hoạt CT vì chưa có token dispatch (CT hiện trên GitHub Actions, Jenkins sau). Mục alert → CT còn mở.

### Phase 7: Tài liệu và demo (#9, #14)
- [x] README, sơ đồ, runbook (bật lab, Ansible, deploy, rollback, backup, destroy), dàn ý báo cáo; mục so sánh ArgoCD vs Flux.
- [x] Demo: predict (portal) → thêm data → CT (Jenkins) → duyệt PR → ArgoCD → dashboard đổi version → rollback (revert) → đổi module.

**Kết quả (2026-12-12):** `docs/DEMO.md` (diễn tập thật: data tốt → deploy; data đêm → loại → retrain YOLO11s → deploy), `docs/REPORT_OUTLINE.md`. CT/release vẫn trên GitHub Actions (Jenkins sau).

## 8. Ước lượng chi phí (giá niêm yết, cần xác nhận lại trên console)

2 × t3.large ≈ 0,17 USD/giờ → ≈ 0,7 USD mỗi phiên 4 giờ; EBS 80 GB (2 × 40 GB gp3) ≈ 6,4 USD/tháng + 2 EIP ≈ 7,2 USD/tháng, tính cả khi máy tắt. Ngân sách lab 50 USD.

## 9. Cần xác nhận với thầy

- [ ] Các công cụ này bắt buộc trong đồ án, hay chỉ là nội dung thực hành sẽ được hỏi?
- [ ] Có cần cài cả Flux và ArgoCD không? (plan hiện tại: chỉ ArgoCD, Flux tìm hiểu)
- [ ] Được dùng k3s thay cho Kubernetes đầy đủ không?
