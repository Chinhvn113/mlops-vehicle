# Kịch bản thuyết trình: Vehicle Detection MLOps Platform

Dùng với trang slide HTML (docs/demo/mlops-vehicle-slides.html). Tổng thời lượng khoảng 15 phút: 12 phút trình bày, 3 phút video demo.

## Cách điều khiển khi trình bày

- → hoặc Space: mở bước kế tiếp; hết bước thì sang slide sau. ←: lùi lại.
- Bấm thẳng vào thẻ một bước: mở code của bước đó. Bấm lại hoặc Esc: đóng.
- P hoặc nút Trình chiếu: mở cửa sổ chỉ có slide (kéo sang máy chiếu, bấm F), cửa sổ này thành màn hình người nói: slide kế tiếp, ghi chú tô sáng theo bước, đồng hồ. Cần mở file trực tiếp bằng Chrome/Edge và cho phép popup.
- N: hiện speaker notes. F: toàn màn hình.
- Trên slide Kiến trúc, bấm vào một khối để nhảy tới phần đó.
- Dòng code tô xanh là dòng cần chỉ vào khi nói.

## Phân bổ thời gian

| # | Slide | Thời lượng | Số lần bấm |
|---|---|---|---|
| 1 | Mở đầu | 0:20 | 0 |
| 2 | Problem & Goals | 0:40 | 0 |
| 3 | Architecture & Tech Stack | 1:00 | 1 (repo) |
| 4 | Phase 0: Infrastructure as Code | 1:15 | 4 |
| 5 | CI | 1:30 | 5 |
| 6 | CT | 2:00 | 7 |
| 7 | CD | 1:30 | 5 |
| 8 | Serving & Monitoring | 1:15 | 4 |
| 9 | Live Demo | 3:30 | video |
| 10 | Results & Takeaways | 0:50 | 0 |
| | Hỏi đáp | 3–5 phút | |

## Slide 1. Mở đầu (0:20)

Nói: "Chào thầy và các bạn. Nhóm em trình bày đề tài nhận diện phương tiện giao thông bằng YOLO. Phần chính hôm nay không nằm ở model, mà ở hệ thống MLOps phía sau: làm sao để một thay đổi về code hay dữ liệu đến được production một cách tự động và an toàn. Toàn bộ những gì nhóm trình bày đều chạy thật trên AWS, và code trên slide là code thật trong repo."

Chuyển: "Trước hết, vì sao cần một hệ thống như vậy."

## Slide 2. Problem & Goals (0:40)

Nói: "Model của nhóm nhận diện năm loại xe từ camera. Nhưng train xong chưa phải là xong. Mời thầy nhìn hình bên phải: cùng một đoạn video 12 giây. Bình thường model thấy trung bình 1,44 xe mỗi frame, làm tối còn 1,13, làm mờ chỉ còn 0,66. Production lại không có nhãn, nên không ai báo cho mình biết model đang sót xe.

Thêm nữa, code, dữ liệu và model đều thay đổi, deploy bằng tay rất dễ nhầm bản; và một model kém hơn vẫn lên production được nếu không ai so sánh trước.

Vì vậy nhóm đặt ba mục tiêu: tự động hóa bằng code, kiểm soát mọi thay đổi qua PR, và train lại khi dữ liệu bị lệch."

Chuyển: "Ba mục tiêu đó ghép lại thành kiến trúc sau."

## Slide 3. Architecture & Tech Stack (1:00)

Nói: "Đây là toàn bộ hệ thống. Có hai đường vào. Đường thứ nhất là code: lập trình viên mở pull request, CI kiểm tra, rồi CD đưa lên Kubernetes. Đường thứ hai là dữ liệu: có dữ liệu mới thì CT train lại và chấm điểm. Model tốt hơn thì CT mở một Release PR, và PR này cũng phải qua CI như code. Nên code và model đi chung một đường lên production.

Khi model đã chạy, Monitoring theo dõi ảnh đầu vào; ảnh bị lệch thì có alert để chạy lại CT. Đó là vòng khép kín.

Bên phải là công cụ của từng phần. Nhóm chọn theo hai tiêu chí: chạy được trên hai máy EC2 nhỏ, và cấu hình được bằng file trong Git."

Bấm "Xem cấu trúc repo": "Mọi thứ nằm trong một repo: Terraform, Ansible, ba workflow CI, CT và build-release, pipeline ML, module model, API, cấu hình deploy. Vì là file trong Git nên thay đổi nào cũng đi qua PR."

Đóng khung (×), chuyển: "Bây giờ em đi vào từng phần, bắt đầu từ hạ tầng." (Có thể bấm khối Infrastructure để nhảy sang.)

## Slide 4. Phase 0: Infrastructure as Code (1:15)

Mở đầu: "Mọi thứ bắt đầu từ một tài khoản AWS trống, qua bốn bước. Thực tế Terraform tạo 15 resource trong 41 giây."

- Bấm 1, Provision: "Terraform tạo security group và hai máy EC2. Dòng xanh: mỗi máy gắn security group chỉ mở HTTP và HTTPS; quản trị đi qua SSM chứ không mở SSH."
- Bấm 2, Secrets: "Mật khẩu được sinh ngẫu nhiên bằng `secrets.token_urlsafe` và cất vào SSM Parameter Store. Đã có thì không ghi đè, và không có mật khẩu nào nằm trong Git."
- Bấm 3, Configure: "Ansible kết nối bằng `aws_ssm`, nên không cần cổng SSH. Máy ci cài Docker, Harbor, Jenkins; máy k8s cài k3s, Argo CD, MLflow."
- Bấm 4, Hand over: "Bước cuối là root app của Argo CD, trỏ vào thư mục `deploy/argocd` trong Git, bật `selfHeal`. Từ đây ai sửa tay trên cluster thì Argo CD đưa về đúng như Git."

Ý chốt: "Terraform tạo ra máy, Ansible cài bên trong máy; k3s là Kubernetes rút gọn, chạy được trên máy nhỏ mà vẫn dùng Helm và Argo CD như bình thường."

Chuyển: "Có hạ tầng rồi. Vậy code mới được kiểm tra thế nào trước khi lên đó?"

## Slide 5. CI: Continuous Integration (1:30)

Mở đầu: "Mỗi PR chạy năm job trên GitHub Actions. Còn một check đỏ là chưa merge được."

- Bấm 1, Code Quality: "Ruff kiểm tra cách viết và format, pytest chạy unit test và contract test cho mọi module model."
- Bấm 2, Train Smoke: "Dựng dataset nhỏ từ manifest rồi chạy cả pipeline CT, một epoch, với MLflow local. Mục đích không phải lấy model tốt, mà chắc rằng pipeline train không gãy."
- Bấm 3, Image Scan: "Build Docker image, chạy container thật rồi gọi API. Sau đó Trivy quét: có lỗ hổng mức CRITICAL là fail."
- Bấm 4, Infra & Secrets: "Terraform fmt và validate, và Gitleaks quét lịch sử Git tìm secret bị lộ."
- Bấm 5, ci-ok: "Branch protection chỉ cần một check là `ci-ok`. Job này luôn chạy và fail nếu bất kỳ job nào trong `needs` không xanh."

Ý chốt: "Thực tế PR #50 chạy sáu job hết 2 phút 50 giây; PR #54 có lỗi thật và đã bị unit test chặn. Nhóm chọn GitHub Actions vì không phải dựng server và kết quả hiện ngay trong PR; Jenkins là bước chuyển tiếp theo."

Chuyển: "CI trả lời code có lỗi hay không. Còn model mới có tốt hơn hay không thì phải nhờ đến CT."

## Slide 6. CT: Continuous Training (2:00)

Mở đầu: "CT chạy khi có dữ liệu mới, theo lịch hằng tuần, hoặc khi có drift. Bên dưới là kết quả thật: bản một epoch bị loại, bản 12 epoch được release."

- Bấm 1, Dataset: "Dataset dựng từ một manifest trong Git, mỗi file kèm SHA-256. Sai hash là dừng, nên cùng một commit thì ra cùng dữ liệu."
- Bấm 2, Train: "Train YOLO11 bằng Ultralytics, tham số lấy từ module, seed cố định."
- Bấm 3, Export: "Xuất sang ONNX. Lúc phục vụ chỉ cần ONNX Runtime trên CPU, không cần PyTorch nên image nhẹ hơn."
- Bấm 4, Evaluate: "Chấm mAP50 và độ trễ p95 trên test set. Điểm quan trọng: dòng `evaluate_production` chấm luôn model đang chạy trên cùng test set, để so sánh công bằng."
- Bấm 5, Register: "Kết quả lưu vào MLflow: tạo model version, gắn alias challenger; qua gate thì lên champion. Sau này tra lại được version nào, điểm bao nhiêu, vì sao bị loại."
- Bấm 6, Gate (lần 1): "Quality gate có bốn điều kiện: mAP50 tối thiểu 0,30; không tụt quá 0,02 so với champion; p95 không quá 300 mi-li-giây; và phải tốt hơn model production. Sai một là loại. Bản một epoch đạt 0,294, thua production 0,464, nên bị loại. Bản 12 epoch đạt 0,817 thì qua."
- Bấm 7, Gate (lần 2): "Chỉ khi gate PASS, job `release-pr` mới chạy: sửa `deploy/release.env`, push nhánh mới và mở PR. PR này lại đi qua CI như code bình thường."

Chuyển: "Model đã qua gate. Vậy nó lên production bằng cách nào?"

## Slide 7. CD: Continuous Delivery with GitOps (1:30)

Mở đầu: "Nguyên tắc: Git ghi bản nào thì production chạy bản đó. Người duyệt chỉ cần merge Deploy PR."

- Bấm 1, Build: "Pipeline lấy đúng version từ MLflow, đóng vào Docker image và smoke test container."
- Bấm 2, Scan & Store: "Image đẩy lên Harbor, tag là git SHA. Harbor quét bằng Trivy lúc push; pipeline chờ kết quả, có lỗ hổng CRITICAL là dừng. Image phát hành thực tế có 0 CVE CRITICAL."
- Bấm 3, Deploy PR: "Nếu sạch, bot chỉ đổi tag và digest trong `values-prod.yaml` rồi mở Deploy PR."
- Bấm 4, Sync: "Argo CD theo dõi Git; merge xong thì nó render Helm chart và cập nhật cluster. Thực tế sync 38 giây sau khi merge."
- Bấm 5, Live: "Rolling update với `maxUnavailable: 0`: pod mới phải qua readiness `/ready` thì pod cũ mới tắt, nên dịch vụ không gián đoạn."

Ý chốt: "Ba tình huống lỗi phía dưới: image có lỗ hổng thì dừng; pod mới lỗi thì pod cũ vẫn phục vụ; muốn quay lại chỉ cần revert Deploy PR. Nhóm chọn GitOps vì GitHub không cần giữ quyền vào cluster, Argo CD tự kéo cấu hình về."

Chuyển: "Model đã lên production. Việc còn lại là biết khi nào nó bắt đầu kém đi."

## Slide 8. Serving & Monitoring (1:15)

Mở đầu: "Production không có nhãn, nên nhóm theo dõi chính ảnh đầu vào."

- Bấm 1, Model API: "Camera gửi ảnh vào `POST /predict`. API kiểm API key bằng `hmac.compare_digest`, sai là trả 401, rồi chạy ONNX Runtime, chỉ cần CPU."
- Bấm 2, Metrics: "Mỗi ảnh được đo độ sáng và độ nét, cùng độ trễ suy luận; Prometheus thu, Grafana vẽ như ảnh vừa xem."
- Bấm 3, Drift alert: "Luật `InputDriftDark`: độ sáng trung bình dưới 0,25, có ít nhất 30 ảnh trong 10 phút, kéo dài 2 phút thì Alertmanager báo. Ảnh mờ có luật `InputDriftBlurry` tương tự. Nhóm gửi thử 90 ảnh tối, alert bật sau 2 phút."
- Bấm 4, Retrain: "Dispatcher nhận alert, có cooldown, rồi gọi GitHub `repository_dispatch` để chạy CT. Trong lab chưa có token cho bước này, nên lần đó nhóm chạy CT bằng tay."

Chuyển: "Đó là toàn bộ flow. Bây giờ mời thầy và các bạn xem hệ thống chạy thật."

## Slide 9. Live Demo (3:30)

Nói trước khi phát: "Video quay từ hệ thống chạy thật ngày 15/12/2026, đã tăng tốc 1,15 lần. Có ba đoạn ngắn."

Bấm vào video ở màn hình người nói rồi kéo tới từng mốc; cửa sổ chiếu phát theo, có tiếng:
- Đoạn 1, 0:10 đến 1:27, Code path: "PR có lỗi thật bị CI chặn, sửa xong thì lên production."
- Đoạn 2, 2:30 đến 2:58, CT: "Cùng một bộ dữ liệu, bản một epoch bị gate loại, bản 12 epoch được đi tiếp."
- Đoạn 3, 4:14 đến 4:36, Before / After: "Cùng video test ban đầu, qua API production: model cũ bên trái, model mới bên phải."

Dự phòng: nếu video không phát được, dùng năm thẻ bên phải để kể lại từng đoạn.

Chuyển: "Em xin tóm lại bằng vài con số."

## Slide 10. Results & Takeaways (0:50)

Nói: "Từ lúc push code đến khi chạy thật mất 13 phút 33 giây, tính cả một lần CI báo đỏ. Một model mới mất gần 12 phút từ Release PR đến production. Argo CD sync trong 38 giây. Và mAP50 tăng từ 0,464 lên 0,817.

Hệ thống vẫn còn giới hạn: nhãn do yolo11x gán, chưa có người kiểm lại; dữ liệu từ một camera, một buổi chiều; ảnh đêm là ảnh làm tối; CT cho model camera chạy trên máy của nhóm; và alert chưa tự gọi được CT trong lab. Bước tiếp theo là chuyển pipeline sang Jenkins và nối nốt alert với CT.

Điều nhóm tâm đắc nhất: code và model đi chung một đường qua Git, cái gì chưa đạt thì không lên được production. Em cảm ơn thầy và các bạn đã lắng nghe. Nhóm xin nhận câu hỏi."

## Chuẩn bị hỏi đáp

- Vì sao không đo accuracy trực tiếp ở production? Production không có nhãn. Nhóm đo độ sáng, độ nét của ảnh đầu vào làm tín hiệu drift, rồi dùng test set có nhãn trong CT để chấm model.
- Vì sao phải so với model production, không chỉ một ngưỡng cố định? Ngưỡng 0,30 chỉ chặn model quá kém. Một bản đạt, ví dụ, 0,40 vẫn qua ngưỡng nhưng kém bản đang chạy (0,464). So trên cùng test set với model production mới bảo đảm bản mới thật sự tốt hơn. Bản một epoch (0,294) trượt cả hai điều kiện.
- Rollback thế nào? Revert Deploy PR; Argo CD sync về bản cũ. Pod mới lỗi thì rolling update không tắt pod cũ.
- Secret để ở đâu? SSM Parameter Store, sinh bằng script, không nằm trong Git; Gitleaks quét trong CI.
- Vì sao Terraform và Ansible cùng lúc? Terraform tạo máy và mạng; Ansible cài phần mềm bên trong máy, qua SSM.
- Vì sao k3s? Kubernetes rút gọn, chạy trên EC2 nhỏ mà vẫn dùng Helm, Argo CD như cluster thật.
- Vì sao ONNX? Serving chỉ cần ONNX Runtime trên CPU, image nhẹ hơn, không cần PyTorch.
- Vì sao GitHub Actions, sau mới Jenkins? Không phải dựng và bảo trì server, kết quả hiện trong PR; Jenkins linh hoạt hơn nhưng phải tự vận hành.
