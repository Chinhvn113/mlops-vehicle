"""Soft ambient background music, synthesised from scratch (no samples, no licence to track).

    python tools/demo_video/music.py OUT.wav SECONDS

Warm pad on a slow Cmaj7 - G6 - Am7 - Fmaj7 loop, a quiet bass and a sparse bell arpeggio, 48 kHz stereo.
build.py --voice mixes it under the narration (ducked while someone speaks).
"""

from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 48000
BEAT = 60 / 66  # 66 bpm
CHORD_BEATS = 8
# MIDI notes: pad voicing, bass root, arpeggio notes (an octave up)
CHORDS = [
    ([48, 55, 59, 64], 48, [72, 76, 79, 83]),  # Cmaj7
    ([47, 55, 59, 64], 43, [71, 74, 79, 76]),  # G6/B
    ([45, 52, 55, 60], 45, [69, 72, 76, 79]),  # Am7
    ([45, 53, 57, 64], 41, [69, 72, 77, 76]),  # Fmaj7
]


def hz(m: int) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def envelope(n: int, attack: float, release: float) -> np.ndarray:
    e = np.ones(n)
    a, r = min(n, int(attack * SR)), min(n, int(release * SR))  # a last, short chord
    e[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    e[-r:] *= np.cos(np.linspace(0, np.pi / 2, r)) ** 2
    return e


def pad_note(f: float, n: int, rng: np.random.Generator) -> np.ndarray:
    t = np.arange(n) / SR
    out = np.zeros(n)
    for detune, amp in ((-0.18, 0.5), (0.18, 0.5)):  # two slightly detuned voices: slow chorus
        ph = rng.uniform(0, 2 * np.pi)
        ff = f + detune
        out += amp * (
            np.sin(2 * np.pi * ff * t + ph)
            + 0.25 * np.sin(4 * np.pi * ff * t + ph)
            + 0.06 * np.sin(6 * np.pi * ff * t)
        )
    return out * (0.85 + 0.15 * np.sin(2 * np.pi * 0.11 * t + rng.uniform(0, 6)))  # slow swell


def bell(f: float, n: int) -> np.ndarray:
    t = np.arange(n) / SR
    return (
        (np.sin(2 * np.pi * f * t) + 0.2 * np.sin(2 * np.pi * 2.01 * f * t))
        * np.exp(-t * 2.2)
        * np.minimum(1, t * 200)
    )


def render(seconds: float, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    total = int((seconds + 4) * SR)
    left, right = np.zeros(total), np.zeros(total)
    chord_len = CHORD_BEATS * BEAT
    overlap = 2.0
    k = 0
    while k * chord_len < seconds + 4:
        pad, bass, arp = CHORDS[k % len(CHORDS)]
        start = int(k * chord_len * SR)
        n = min(int((chord_len + overlap) * SR), total - start)
        if n <= SR:
            break
        env = envelope(n, 1.8, overlap)
        for j, m in enumerate(pad):
            s = pad_note(hz(m), n, rng) * env * 0.055
            pan = 0.35 + 0.3 * (j / (len(pad) - 1))
            left[start : start + n] += s * (1 - pan)
            right[start : start + n] += s * pan
        b = np.sin(2 * np.pi * hz(bass) * np.arange(n) / SR) * env * 0.035
        left[start : start + n] += b
        right[start : start + n] += b
        # sparse arpeggio: one bell every other beat, skipping some, in the second half of each bar
        for beat in range(CHORD_BEATS):
            if beat % 2 == 1 or rng.random() < 0.35:
                continue
            at = start + int((beat + 0.5) * BEAT * SR)
            m = arp[(beat // 2 + k) % len(arp)]
            bn = min(int(2.5 * SR), total - at)
            if bn <= 0:
                continue
            s = bell(hz(m), bn) * 0.035
            pan = rng.uniform(0.3, 0.7)
            left[at : at + bn] += s * (1 - pan)
            right[at : at + bn] += s * pan
        k += 1
    st = np.stack([left, right], axis=1)[: int(seconds * SR)]
    fade_in, fade_out = int(3 * SR), int(6 * SR)
    st[:fade_in] *= np.linspace(0, 1, fade_in)[:, None]
    st[-fade_out:] *= np.linspace(1, 0, fade_out)[:, None]
    return st


def write(path: Path, seconds: float) -> Path:
    """Render, then soften with ffmpeg: low-pass and a light echo as room."""
    st = render(seconds)
    st = st / max(1e-9, np.abs(st).max()) * 0.6
    dry = path.with_suffix(".dry.wav")
    with wave.open(str(dry), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(dry),
            "-af",
            "highpass=f=80,lowpass=f=4200,aecho=0.8:0.6:90|170|260:0.30|0.20|0.12,volume=0.9",
            "-ar",
            str(SR),
            str(path),
        ],
        check=True,
    )
    dry.unlink()
    return path


if __name__ == "__main__":
    write(Path(sys.argv[1]), float(sys.argv[2]))
