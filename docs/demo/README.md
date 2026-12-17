# Demo video: Terraform → Ansible → CI → CT → CD → monitoring, run for real

Three videos from the same live platform: **source 1** [`pipeline-demo.mp4`](pipeline-demo.mp4) (12.5 min, every
phase and node: Terraform, Ansible, CI, Jenkins, CT, CD, monitoring), **source 2** [`flow-demo.mp4`](flow-demo.mp4)
(about 5 min, two changes followed end to end; [below](#source-2-two-journeys-to-production-about-5-minutes)) and
**source 3** [`ct-video-demo.mp4`](ct-video-demo.mp4) (a model trained on frames of the test video itself;
[below](#source-3-a-model-trained-from-the-test-video)).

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

## Source 3: a model trained from the test video

[`ct-video-demo.mp4`](ct-video-demo.mp4) (+ [`ct-video-demo.vi.srt`](ct-video-demo.vi.srt)), scenes in
`tools/demo_video/story_cam.py`. Vietnamese voice-over reads every caption word for word (VieNeu-TTS v3 Turbo,
preset voice Ngọc Huyền, `tools/demo_video/voice.py`; symbols such as `#60`, `23:37:40` or `release.env` are spelled
out for the voice only), over soft music synthesised by `tools/demo_video/music.py` and ducked under the voice.
Each line was checked by transcribing it back with Whisper (large-v3-turbo) inside its caption window.
The code journey is the one from source 2 (PR #54, #55). The model journey starts
and ends at the test video, and this time the model really learns from that camera.

**Data from the video** (`ml/data/video_frames.py`, PR [#56](https://github.com/Chinhvn113/mlops-vehicle/pull/56)).
Frames are cut from the full 35-minute StraMS video and split by time, never at random, because neighbouring frames
are near copies:

| Split | Video time | Frames |
|---|---|---|
| test | 18:30–19:35, the clip shown in every demo, 1 per second | 65 + 65 darkened (brightness ×0.15) = 130 |
| val | 15:00–18:00, every 4 s | 68 |
| train | the rest, every 3 s, one in three also darkened | 770 |
| buffer | 30 s on each side of the test stretch | none |

Labels come from a larger model (yolo11x, COCO, imgsz 1280, conf 0.35), mapped to the five vehicle classes:
2470 boxes. `data/video_manifest.json` (in git) holds each frame's time, hash and labels; the frames and the video
are not committed, and `python -m ml.data.video_frames fetch` cuts them again and checks the hashes.

**CT with a production check** (`ct.py --compare-production`): the module in `deploy/release.env` is benchmarked on
the same test frames, and the gate passes a candidate only if its mAP50 is above production's.

| Run (`vehicle_yolo11n_cam`, fine-tuned from yolo11n) | mAP50 | p95 | Production on the same frames | Gate |
|---|---|---|---|---|
| v1, 1 epoch | 0.294 | 165 ms | `vehicle_yolo11s_coco` v1: 0.464 | rejected |
| v2, 12 epochs (22:15–23:26, CPU) | 0.817 | 211 ms | 0.464 | passed |

v2 then went through the same path as code: release [PR #59](https://github.com/Chinhvn113/mlops-vehicle/pull/59)
(opened 23:27:12) → [CI](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49589398370) → merge 23:31:00 →
[Build & release](https://github.com/Chinhvn113/mlops-vehicle/actions/runs/49590230787) (model v2 from MLflow, image
`7f343db` on Harbor) → deploy [PR #60](https://github.com/Chinhvn113/mlops-vehicle/pull/60/files) → CI → merge
23:37:40 → Argo CD → `/ready` = `vehicle_yolo11n_cam` v2 at 23:39:03. PR release to live: 11 m 51 s.

The test clip through the live API afterwards, vehicles per frame with confidence ≥ 0.3: at night 1.53 → 2.86,
by day 2.21 → 2.85 (the "before" numbers are the source 2 run of `vehicle_yolo11s_coco` v1).

Said plainly:

- The labels are the teacher's, not checked by a person, so mAP here measures agreement with yolo11x on this
  camera. Train and test come from one camera and one afternoon; the time split keeps them apart, but it says
  nothing about other cameras.
- CT ran on the operator laptop (the frames are not in git, so a GitHub runner cannot build the set), logging to
  the lab MLflow. The release PR was opened by hand with the same branch, title and file change that `ct.yml` makes.
- Darkening is a simulation of night, not real night footage.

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
# source 3: the full video (uvx yt-dlp ... -f "bv*[height<=720][ext=mp4]" -o datasets/youtube/strams_full_720.mp4),
# frames: python -m ml.data.video_frames fetch --video ... --manifest data/video_manifest.json --out $A/v3/dataset
# CT logs and results in $A/v3 (ct_A/B, result_A/B.json, train/b_history.json), det_c_<mode>.json in $A/v2
uvx --python 3.11 --with vieneu --with "tokenizers<0.22" python tools/demo_video/voice.py --story story_cam --out $A/voice
python tools/demo_video/build.py --story story_cam --assets $A --clip datasets/youtube/strams_busy.mp4 --out docs/demo/ct-video-demo.mp4 \
  --voice $A/voice --speed 1.15   # narration + music (--music 0 for voice only), played 1.15x
```

Needs ffmpeg with libass, Playwright + Chromium, Pillow, numpy and the DejaVu fonts.

## Credits

- Road traffic footage: *4K Road traffic video for object detection and tracking*, StraMS, YouTube
  (<https://www.youtube.com/watch?v=QuUxHIVUoaY>), 18:30–19:35 (source 3 also shows and trains on frames from the
  rest of the video). Published by the channel as footage for testing object detection; standard YouTube licence
  (not Creative Commons). Only the edited demo and the frame manifest (times, hashes, labels) are committed, never
  the video or its frames; credited on screen and in the closing card.
- Voice (source 3): VieNeu-TTS v3 Turbo (<https://github.com/pnnbao97/VieNeu-TTS>, Apache-2.0, code and preset
  voices per the model card). Music: generated by `tools/demo_video/music.py`, no samples.
- Model: YOLO11, Ultralytics (AGPL-3.0), COCO-pretrained weights. Data: COCO 2017 (annotations CC BY 4.0,
  images under their Flickr licences).
