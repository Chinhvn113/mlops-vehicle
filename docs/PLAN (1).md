# PLAN: Nền tảng MLOps (CI/CD/CT) trên AWS Academy, demo phát hiện xe bằng YOLO11n

Trọng tâm là **quy trình**. AI module chỉ là phần cắm vào và phải thay được mà không sửa API, hạ tầng hay pipeline.

## 0. Luật cho coding agent

1. Tự làm toàn bộ: kiểm tra và cài công cụ, viết code, test, tạo hạ tầng, deploy. Làm tuần tự theo phase, đạt "Nghiệm thu" mới đi tiếp, đánh dấu `[x]`.
2. Cài công cụ còn thiếu theo đúng hệ điều hành (winget / brew / apt), dùng nguồn chính thức, kiểm tra bằng `--version`.
3. Chỉ dừng khi:
   - cần người dùng đăng nhập, Start Lab, dán credential, nhập mật khẩu admin, khởi động lại máy;
   - trước `terraform apply` lần đầu (đưa plan và chi phí để duyệt một lần);
   - trước mọi thao tác `destroy`, xóa dữ liệu hoặc thay thế tài nguyên đang có dữ liệu.
4. Không commit secret, `.env`, dataset, weights. Không in credential ra log.
5. Ghi quyết định và lỗi gặp phải vào `docs/DECISIONS.md`. Không bịa số liệu.
6. Pin version dependency và image; pin GitHub Actions theo commit SHA. Tra tài liệu hiện hành trước khi dùng cú pháp.

## 1. Người dùng phải tự làm

- [ ] Đăng ký Canvas, vào Learner Lab, Start Lab, dán credential vào `~/.aws/credentials` (làm lại mỗi phiên).
- [ ] Tạo repo GitHub **public** (license AGPL-3.0 vì dùng Ultralytics) và đăng nhập `gh auth login`.
- [ ] Gửi agent: hạn nộp, ngân sách còn lại của lab, yêu cầu bắt buộc của giảng viên.

## 2. Ràng buộc AWS Academy Learner Lab

- Region `us-east-1`. EC2 `t3.large` (hoặc loại lớn nhất được phép), EBS gp3 40 GB.
- Không tạo IAM role/user/OIDC. EC2 dùng `LabInstanceProfile`.
- Credential tạm theo phiên, GitHub **không giữ** AWS credential.
- Phiên hết hạn thì EC2 có thể bị stop: mọi service phải tự chạy lại.
- Quyền khác nhau giữa các lab: kiểm tra thật trước khi viết Terraform. Nếu `aws_s3_bucket` bị từ chối, tạo bucket bằng CLI.
- Dừng EC2 khi không dùng. Sao lưu về máy trước khi khóa học kết thúc.

## 2b. Trạng thái lab và cách agent kết nối

- Lab đã Start thành công (08/12/2026). Ngân sách hiển thị: đã dùng 0 / 50 USD (người dùng xác nhận lại). Mỗi phiên có đồng hồ đếm ngược khoảng 4 giờ.
- Agent chạy trên **máy của người dùng**, không dùng terminal trong trình duyệt của lab.
- Credential: người dùng tự dán vào `~/.aws/credentials` (Windows: `%USERPROFILE%\.aws\credentials`). Agent không yêu cầu dán vào chat, không in, không commit.
- Đầu mỗi phiên, agent chạy `aws sts get-caller-identity --region us-east-1`. Nếu lỗi hết hạn thì DỪNG và nhờ người dùng Start Lab, dán credential mới.
- Trước Phase 3: người dùng lưu nội dung Readme của lab (mục region và service restrictions) vào `docs/lab-readme.md`; agent làm theo file đó nếu khác với plan.

## 3. Stack

| Việc | Công cụ |
|---|---|
| CI, CT, build | GitHub Actions (runner của GitHub) |
| Image registry | GHCR |
| CD | Pull-based: systemd timer trên EC2 |
| Chạy | Docker Compose trên 1 EC2 |
| IaC | Terraform (VPC, SG, EC2, Elastic IP, S3) |
| Tracking, registry | MLflow, alias `champion` / `challenger`, artifact trên S3 |
| Giám sát | Prometheus + Grafana |
| HTTPS, auth | Caddy |
| Model | YOLO11n, serving bằng ONNX Runtime CPU |

Không dùng Kubernetes, GitLab, Jenkins, SageMaker.

```
git push ─> CI (lint, test, build thử)
data/params/schedule ─> CT (dựng data, train, evaluate, gate) ─> MLflow ─> S3
champion mới ─> PR đổi deploy/release.env ─> merge ─> build image ─> GHCR
EC2 timer ─> thấy release mới ─> pull ─> smoke test ─> chạy / rollback
API ─> Prometheus ─> Grafana ─> cảnh báo drift ─> kích hoạt CT
```

## 4. Dataset giả lập

- Nguồn: **COCO val2017**, lọc 5 lớp: `bicycle, car, motorcycle, bus, truck`.
- `ml/data/make_dataset.py` đọc annotation, chọn khoảng 500 ảnh với seed cố định, tải đúng các ảnh đó, chuyển sang format YOLO, chia 70/15/15.
- Commit `data/manifest.json` (ID ảnh, split, hash). CT dựng lại được dataset mà không cần AWS credential.
- Test set cố định. Giả lập "dữ liệu mới" bằng cách thêm một lô ID vào phần train.
- CI dùng tập tí hon (khoảng 20 ảnh).
- Ghi nguồn và điều khoản của COCO trong README.

## 5. Hợp đồng để thay AI module

```
modules/
├── base.py                 # interface chung
└── vehicle_yolo11n/
    ├── module.yaml         # tên, task, lớp, input size, metric chính, ngưỡng gate, requirements
    ├── train.py            # nhận data dir, trả run MLflow
    ├── evaluate.py         # trả metrics.json
    ├── export.py           # trả model.onnx
    └── predictor.py        # load(model_dir), predict(image) -> JSON chuẩn
```

- JSON chuẩn: `{module, model_version, detections:[{label, confidence, bbox}], latency_ms}`.
- API, pipeline và dashboard chỉ biết interface này. Module đang dùng chọn bằng `ACTIVE_MODULE` trong `deploy/release.env`, cùng với `MODEL_VERSION`.
- Có contract test chạy cho mọi module trong `modules/`.
- Có thêm module `dummy` (trả kết quả cố định) để chứng minh thay module không sửa lõi.
- Muốn so champion với challenger thì phải cùng task, cùng test set, cùng metric. Đổi task thì tạo baseline mới.
- YOLO11 export ONNX cần hậu xử lý và NMS trong `predictor.py`; kiểm tra shape output thực tế.

## 6. Cấu trúc repo

```
app/  modules/  ml/data/  tests/  data/manifest.json
infra/  deploy/  scripts/  docs/
.github/workflows/{ci,ct,build-release}.yml
Dockerfile  Makefile  .env.example  README.md
```

## 7. Các phase

### Phase 0: Chuẩn bị máy
- [x] `scripts/setup.ps1` và `scripts/setup.sh`: cài nếu thiếu Git, Python 3.11, Docker, AWS CLI v2, Session Manager plugin, Terraform, GitHub CLI, make.
- [x] Tạo khung repo, ruff, pytest, `.gitignore`.

**Nghiệm thu:** script chạy lại lần hai không lỗi; `make lint test` pass.

### Phase 1: AI module và API (local)
- [x] Script dataset, module `vehicle_yolo11n`, module `dummy`, contract test.
- [x] FastAPI: `/predict`, `/health`, `/ready`, `/metrics`, trang upload; giới hạn 5 MB; API key cho `/predict`.
- [x] Dockerfile non-root, image serving không chứa torch; `compose.yaml`.
- [x] Train baseline local, đặt ngưỡng gate dựa trên kết quả đo được.

**Nghiệm thu:** `make up` rồi gọi `/predict` trả đúng; đổi `ACTIVE_MODULE=dummy` vẫn chạy.

### Phase 2: CI
- [x] `ci.yml` cho PR: ruff, pytest, contract test, train smoke 1 epoch, `terraform validate`, build image, integration test, Trivy, gitleaks.
- [x] Bảo vệ nhánh `main`: bắt buộc PR và CI xanh.

**Nghiệm thu:** PR cố ý làm hỏng bị chặn.

### Phase 3: AWS
- [x] `aws sts get-caller-identity`, kiểm tra quyền EC2, S3, SSM; ghi lại.
- [x] Terraform: SG chỉ mở 80/443, không mở 22 (dùng SSM); IMDSv2 hop limit 2; `user_data` cài Docker.
- [x] Compose trên EC2: MLflow (SQLite trên volume, `--artifacts-destination s3://...`), Caddy HTTPS + basic auth, API, Prometheus, Grafana.
- [x] Mật khẩu sinh ngẫu nhiên, lưu ngoài git; đưa vào GitHub Secrets bằng `gh secret set`.
- [x] Backup MLflow DB lên S3 hằng ngày.

**Nghiệm thu:** mở được MLflow qua HTTPS; stop/start EC2 thì mọi service tự lên.

### Phase 4: CT
- [ ] `ct.yml` kích hoạt bởi: đổi manifest/params/module, lịch hằng tuần, chạy tay, `repository_dispatch` (drift).
- [ ] Các bước: kiểm tra MLflow sống → dựng data → validate data → train (CPU, ảnh 416, số epoch nhỏ) → evaluate → export → đăng ký `challenger`.
- [ ] Gate: đạt ngưỡng tối thiểu, không kém champion quá mức cho phép, latency đạt. Đạt thì gán `champion` và mở PR đổi `MODEL_VERSION`.
- [ ] EC2 đang tắt thì workflow dừng sớm với thông báo rõ.

**Nghiệm thu:** thêm lô dữ liệu → PR model mới tự xuất hiện; model kém bị loại.

### Phase 5: CD
- [ ] `build-release.yml`: khi `deploy/release.env` hoặc code serving đổi trên `main` → tải đúng model version từ MLflow → build → push GHCR tag = git SHA → cập nhật nhánh `release` (cần approve).
- [ ] EC2: systemd timer theo dõi nhánh `release`, chạy `deploy.sh`: pull, up, kiểm tra `/ready` và ảnh mẫu, lỗi thì rollback và không thử lại release hỏng.

**Nghiệm thu:** merge → tự deploy; image hỏng → rollback; revert PR → quay về model cũ.

### Phase 6: Monitoring
- [ ] Dashboard: request, lỗi, p95 latency, CPU/RAM/disk, confidence, tỉ lệ ảnh không phát hiện, model version, module.
- [ ] Alert API down, lỗi cao, disk đầy. Drift (tín hiệu gián tiếp) gọi `repository_dispatch` bằng token quyền tối thiểu, có thời gian chờ để không train lặp.

**Nghiệm thu:** gửi ảnh làm tối/mờ hàng loạt → alert → CT chạy.

### Phase 7: Tài liệu và demo
- [ ] README, sơ đồ, runbook (bật lab, deploy, rollback, backup, destroy), dàn ý báo cáo.
- [ ] Demo: predict → thêm data → CT → duyệt PR → CD → dashboard đổi version → rollback → đổi module.

## 8. Mở rộng (chỉ khi giảng viên yêu cầu)

Chuyển phần serving sang **k3s** trên cùng EC2 (Deployment, readiness probe, rolling update). Giữ nguyên image, CI và CT.
