# Demo video: Terraform → Ansible → CI → CT → CD → monitoring, run for real

Two videos from the same live run: **source 1** [`pipeline-demo.mp4`](pipeline-demo.mp4) (12.5 min, every phase and
node: Terraform, Ansible, CI, Jenkins, CT, CD, monitoring) and **source 2** [`flow-demo.mp4`](flow-demo.mp4)
(about 5 min, two changes followed end to end; [below](#source-2-two-journeys-to-production-about-5-minutes)).

[`pipeline-demo.mp4`](pipeline-demo.mp4) (1920x1080, Vietnamese captions burned in; the same captions as
[`pipeline-demo.vi.srt`](pipeline-demo.vi.srt)). Recorded on 2026-12-15 (issue #48, PR #49) on a platform built from
scratch in an AWS Learner Lab: two EC2 hosts (`ci`: Harbor + Jenkins, `k8s`: k3s + Argo CD + MLflow + monitoring).

Every phase is filmed from the hub's `/flow` page (`make hub`, `hub/static/flow.html`): one box per real node, read
live from Terraform state, the Ansible log, GitHub Actions, Jenkins, MLflow, Harbor and Argo CD, each labelled with
where it runs (operator laptop, GitHub runner, EC2 ci, EC2 k8s). It was screenshotted every 6 s
(`tools/demo_video/timelapse.py`) and played back with the real clock on screen.

To run the whole flow without touching `main`, Argo CD followed the branch `demo/live` (`-e gitops_revision=demo/live`)
and the data / release / deploy PRs targeted it. Times below are local (UTC+7).

| Phase | What ran | Evidence |
|---|---|---|
| 0 · Terraform | `terraform apply`: 15 resources (VPC, subnet, SG, 2 EC2 + Elastic IP) in 41 s | terminal log in the video |
| 0 · secrets | `scripts/bootstrap_secrets.py` → SSM; MLflow + Harbor credentials → GitHub secrets | terminal log (values never shown) |
| 0 · Ansible | `site.yml` over SSM; two real failures on a fresh account, fixed in this PR (below), last recap `failed=0` on both hosts | timelapse 13:43–15:17 |
| CI | data change [PR #50](https://github.com/Chinhvn113/mlops-vehicle/pull/50): [CI run](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49489192512), 6 jobs, 2 m 50 s; Jenkins `jenkins/Jenkinsfile.ci` build #1, 9 stages, 3 m 26 s, image pushed to Harbor | timelapse, Jenkins stage view |
| CT | merge 15:17:09 → [CT run](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49495844826): `vehicle_yolo11n_coco` v1 rejected (mAP50 0.414 < 0.45) → [retrain run](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49496143317): `vehicle_yolo11s_coco` v1 passed (0.547, p95 93 ms) → [PR #51](https://github.com/Chinhvn113/mlops-vehicle/pull/51) at 15:21:31 | timelapse, MLflow |
| CD | merge 15:24:50 → [Build & release](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49497090681): image `1b0f516` on Harbor, Trivy Critical 0 → [PR #52](https://github.com/Chinhvn113/mlops-vehicle/pull/52/files) → merge 15:29:39 → Argo CD sync 15:30:17 → `/ready` = `vehicle_yolo11s_coco` v1 at 15:30:31 | timelapse, Harbor, Argo CD, `curl` |
| Serving | every frame of a road-traffic clip through `POST /predict`; `/demo` page with Night / Blur / Noise | `tools/demo_video/detect_clip.py` |
| Monitoring | 90 dark images to the live API → `InputDriftDark` + `InputDriftBlurry` firing → drift-dispatcher received them | Grafana, dispatcher log |
| CT (drift) | [CT run](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49498957325): `vehicle_yolo11s_coco` v2 passed → [PR #53](https://github.com/Chinhvn113/mlops-vehicle/pull/53), left for a reviewer | timelapse |

Data change to model live: 13 m 24 s, including two human merges.

What the video says plainly rather than hides:

- The dispatcher had no `GITHUB_DISPATCH_TOKEN` in this lab, so it only logged the alerts. And `repository_dispatch`
  always runs on the default branch, so on `demo/live` the same request was sent as `workflow_dispatch`.
- Bot PRs (#51, #52) get CI through `workflow_dispatch`; their `pull_request` runs stop at `action_required`
  (a GitHub rule for workflow-created PRs, documented in `ci.yml`).
- The hub's k8s Ansible box stays red in the Phase 0 timelapse: it was reading the log of a failed pass; the
  recap of the last pass is shown next.

Fixes found by building a fresh platform (in this PR):

- `ansible/inventory/host_vars/localhost.yml`: tasks delegated to the operator laptop used `sudo` and the system
  Python without boto3.
- `infra/main.tf`: the v1 `user_data` started a compose stack that held port 443, so Caddy could not start.
- `ct.yml` opens the release PR against the branch it ran on; `docs/RUNBOOK.md` lists the per-account values
  (`mlops_bucket`, `HARBOR_*`, domains).

## Source 2: two journeys to production, about 5 minutes

[`flow-demo.mp4`](flow-demo.mp4) (+ [`flow-demo.vi.srt`](flow-demo.vi.srt)), scenes in `tools/demo_video/story_flow.py`.
Source 1 above walks every node; source 2 follows two changes end to end, everything run for real on 2026-12-15.

**1 · Code: push → CI red → fix → CI green → CD → live** (16:31:35 → 16:45:08, 13 m 33 s)

| Step | Evidence |
|---|---|
| PR [#54](https://github.com/Chinhvn113/mlops-vehicle/pull/54): `/ready` also returns `git_sha`; first commit forgets the default | diff in the video |
| CI red: `test_health_and_ready` gets `None`, expects `"unknown"`; `ci-ok` blocks the merge | [run 49508609337](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49508609337) |
| one-line fix, CI green (6/6) | [run 49509325852](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49509325852) |
| merge → Build & release: image `8243bac`, Harbor + Trivy → deploy PR [#55](https://github.com/Chinhvn113/mlops-vehicle/pull/55/files) | [run 49509970381](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49509970381) |
| merge #55 16:44:26 → Argo CD → `/ready` returns `git_sha` at 16:45:08 | `curl` in the video, Argo CD rev 3 |

**2 · Model: test video → data → CT → gate → CI → CD → test video** (15:17:09 → 15:30:31, 13 m 24 s)

| Candidate (same 225 test images) | Benchmark | Gate |
|---|---|---|
| `vehicle_yolo11n_coco` v1 (COCO weights), lab CT | mAP50 0.414, p95 21 ms | rejected (< 0.45) → fallback retrain |
| `vehicle_yolo11n` v1, **fine-tuned 15 epochs** on 350 images, local CT + MLflow | mAP50 0.277, p95 92 ms | rejected (< 0.30) |
| `vehicle_yolo11s_coco` v1 (COCO weights), lab CT | mAP50 0.547, p95 93 ms | passed → PR #51 → CI → CD (PR #52) → live |

The test video is run through both released models (files downloaded from the lab MLflow, served by the same API
image on the laptop): vehicles per frame with confidence ≥ 0.3, at night (brightness ×0.15) 0.71 → 1.53, by day 1.45 → 2.21.
Per-batch hit rates (IoU ≥ 0.5, confidence ≥ 0.3) were measured the same way: night images 12 % → 21 %,
the 50 new images 30 % → 41 %.

Said plainly: the two COCO modules do not train (their `train.py` returns the pretrained weights), so the model
that was deployed was chosen, not trained; the one model that really trained was rejected. A fine-tune good enough
to beat the COCO model needs more than 350 images or a GPU.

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
# 4. live run: $A/live/tl from `python tools/demo_video/timelapse.py --url http://127.0.0.1:8095/flow --out $A/live/tl --every 6 --until-file $A/live/tl/STOP`
#    (stop with `touch $A/live/tl/STOP`), $A/live/shots (service and GitHub pages), $A/live/*.log (terminal output);
#    ui.webm: Playwright recording of /demo
# 5. build (scenes and captions: tools/demo_video/storyboard.py)
python tools/demo_video/build.py --assets $A --clip datasets/youtube/strams_busy.mp4 --out docs/demo/pipeline-demo.mp4
# source 2: $A/v2 holds det_<n|s>_<normal|dark>.json (detect_clip.py against each model), eval_preds.json,
# the demo/live test set, train/v1_history.json (MLflow metric history) and the diff / CI / API logs
python tools/demo_video/build.py --story story_flow --assets $A --clip datasets/youtube/strams_busy.mp4 --out docs/demo/flow-demo.mp4
```

Needs ffmpeg with libass, Playwright + Chromium, Pillow, numpy and the DejaVu fonts.

## Credits

- Road traffic footage: *4K Road traffic video for object detection and tracking*, StraMS, YouTube
  (<https://www.youtube.com/watch?v=QuUxHIVUoaY>), 18:30–19:35. Published by the channel as footage for
  testing object detection; standard YouTube licence (not Creative Commons). Only the edited demo is committed,
  never the source file; credited on screen and in the closing card.
- Model: YOLO11, Ultralytics (AGPL-3.0), COCO-pretrained weights. Data: COCO 2017 (annotations CC BY 4.0,
  images under their Flickr licences).
