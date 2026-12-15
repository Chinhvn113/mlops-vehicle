# Demo video: CI · CT · CD node by node

[`pipeline-demo.mp4`](pipeline-demo.mp4) (1920x1080, Vietnamese captions burned in; the same captions as
[`pipeline-demo.vi.srt`](pipeline-demo.vi.srt)). Every pipeline is shown node by node: what runs, input → output,
what happens on failure, and where it lives in the repository. Recorded on 2026-12-15 (issue #48, PR #49).

| Part | Shows | Evidence (real runs) |
|---|---|---|
| Architecture | git → GitHub Actions (CI, CT, Build & release) → MLflow / Harbor → Argo CD → k3s, drift alert → CT | `docs/PLAN.md` |
| CI, 6 nodes | lint + unit + contract → train smoke → image + integration + Trivy → terraform → gitleaks → `ci-ok` | [CI run on PR #49](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49463203510), all green, 2 m 58 s |
| CT, 8 nodes | MLflow alive → dataset from manifest → validate → train → ONNX → evaluate → register + gate → release PR / retrain | local CT run 2026-12-15: `vehicle_yolo11s_coco` v1, mAP50 0.525, p95 174 ms, gate passed; MLflow registry |
| CT, the 2026-12-12 story | night batch (PR #41) → `vehicle_yolo11n_coco` v6 rejected (mAP50 0.396 < 0.45) → fallback retrain `vehicle_yolo11s_coco` v1 passed (0.525, p95 63 ms) → PR #42 | [CT run](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/48980371072), [retrain run](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/48980522661), [PR #42](https://github.com/Chinhvn113/mlops-vehicle/pull/42) |
| CD, 8 nodes | plan → fetch exact model version → build → smoke test → Harbor + Trivy → deploy PR → Argo CD → rolling update | [Build & release run](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/48981091845), [PR #43](https://github.com/Chinhvn113/mlops-vehicle/pull/43/files) |
| CD live | the platform hosts were stopped, so CD ran for real to the one-host demo VM (`scripts/demo_vm.sh push`): build → ECR → host pulls → `/ready` after 40 s | terminal output in the video |
| Serving | every frame of a road-traffic clip through `POST /predict` of the released image; `/demo` page with Night / Blur / Noise | detections recorded per frame (`tools/demo_video/detect_clip.py`) |
| Monitoring | same 12 s in three conditions: mean detections 1.44 / 1.13 / 0.66 per frame; brightness and sharpness vs the `InputDriftDark` / `InputDriftBlurry` thresholds; alert → `repository_dispatch` → CT | `deploy/monitoring/prometheus.yaml` |

The `/demo` recording runs against the local container (same image as on the demo VM): from this network the
VM answered in 1.4–2.8 s per frame, the local container in ~0.1 s.

## Rebuild

```bash
# 1. footage (not committed: datasets/ is ignored)
uvx yt-dlp --js-runtimes node -f "bv*[height<=1080][ext=mp4]" --download-sections "*00:18:30-00:19:35" \
  -o datasets/youtube/strams_busy.mp4 "https://www.youtube.com/watch?v=QuUxHIVUoaY"
# 2. detections from a running API (make up), for every frame and for the three 12 s drift panels
python tools/demo_video/detect_clip.py datasets/youtube/strams_busy.mp4 $A/det_normal.json --api-key $API_KEY --seconds 65
python tools/demo_video/detect_clip.py datasets/youtube/strams_busy.mp4 $A/det_normal12.json --api-key $API_KEY --start 5 --seconds 12
python tools/demo_video/detect_clip.py datasets/youtube/strams_busy.mp4 $A/det_dark.json --api-key $API_KEY --start 5 --seconds 12 --mode dark
python tools/demo_video/detect_clip.py datasets/youtube/strams_busy.mp4 $A/det_blur.json --api-key $API_KEY --start 5 --seconds 12 --mode blur
# 3. page screenshots (GitHub is public; MLflow: `mlflow ui --backend-store-uri sqlite:///mlflow.db`)
python tools/demo_video/capture.py $A/shots ci_run=https://github.com/<repo>/actions/runs/<id> ...
# 4. terminal output: ct_result.json (ct.py --result), cd_push.log (demo_vm.sh push), dataset.txt, fetch.txt;
#    ui.webm: Playwright recording of /demo
# 5. build (scenes and captions: tools/demo_video/storyboard.py)
python tools/demo_video/build.py --assets $A --clip datasets/youtube/strams_busy.mp4 --out docs/demo/pipeline-demo.mp4
```

Needs ffmpeg with libass, Playwright + Chromium, Pillow, numpy and the DejaVu fonts.

## Credits

- Road traffic footage: *4K Road traffic video for object detection and tracking*, StraMS, YouTube
  (<https://www.youtube.com/watch?v=QuUxHIVUoaY>), 18:30–19:35. Published by the channel as footage for
  testing object detection; standard YouTube licence (not Creative Commons). Only the edited demo is committed,
  never the source file; credited on screen and in the closing card.
- Model: YOLO11, Ultralytics (AGPL-3.0), COCO-pretrained weights. Data: COCO 2017 (annotations CC BY 4.0,
  images under their Flickr licences).
