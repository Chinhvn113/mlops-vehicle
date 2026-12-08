"""The drift transformations must really cross the alert thresholds in deploy/prometheus/alerts.yml."""

import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from app.main import _image_stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from drift_demo import transform  # noqa: E402


def _textured(size=(320, 240)):
    """Seeded photo-like stand-in: smooth gradient + texture (real COCO images: sharpness 7-16)."""
    rng = np.random.default_rng(0)
    h, w = size[1], size[0]
    base = np.linspace(60, 200, w)[None, :, None].repeat(h, 0).repeat(3, 2)
    arr = np.clip(base + rng.normal(0, 25, (h, w, 3)), 0, 255).astype(np.uint8)
    return Image.fromarray(arr)


SAMPLE = _textured()


def _stats(mode):
    return _image_stats(transform(SAMPLE, mode, random.Random(0)))


def test_normal_is_above_thresholds():
    brightness, sharpness = _stats("normal")
    assert brightness >= 0.25 and sharpness >= 3


def test_dark_crosses_brightness_threshold():
    brightness, _ = _stats("dark")
    assert brightness < 0.25


def test_blur_crosses_sharpness_threshold():
    _, sharpness = _stats("blur")
    assert sharpness < 3


def test_noise_changes_image():
    noisy = transform(SAMPLE, "noise", random.Random(0))
    assert list(noisy.getdata())[:50] != list(SAMPLE.getdata())[:50]
