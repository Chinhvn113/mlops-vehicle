"""Licence/size filtering and attribution of scripts/demo_videos.py (offline)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from demo_videos import attribution, local_name, select, to_entry  # noqa: E402


def _page(licence, mime="video/webm", size=5_000_000, height=720, seconds="30.0"):
    return {
        "title": "File:Some road, clip.webm",
        "imageinfo": [
            {
                "url": "https://upload.wikimedia.org/x.webm",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:x.webm",
                "sha1": "a" * 40,
                "size": size,
                "width": 1280,
                "height": height,
                "mime": mime,
                "metadata": [{"name": "playtime_seconds", "value": seconds}],
                "extmetadata": {
                    "LicenseShortName": {"value": licence},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
                    "Artist": {"value": '<a href="/wiki/User:X">Jane &amp; Co</a>'},
                },
            }
        ],
    }


def test_licences_allowing_redistribution_are_kept():
    for lic in ("CC0", "Public domain", "CC BY 3.0", "CC BY-SA 4.0", "CC BY-SA 3.0 nl"):
        assert to_entry(_page(lic)) is not None, lic


def test_restrictive_or_unknown_licences_and_non_video_are_dropped():
    for lic in ("CC BY-NC 4.0", "CC BY-ND 4.0", "Fair use", ""):
        assert to_entry(_page(lic)) is None, lic
    assert to_entry(_page("CC0", mime="image/jpeg")) is None


def test_entry_fields_are_plain_text():
    e = to_entry(_page("CC BY-SA 4.0"))
    assert e["author"] == "Jane & Co"
    assert e["seconds"] == 30.0


def test_select_limits():
    ok = to_entry(_page("CC0"))
    big = to_entry(_page("CC0", size=500_000_000))
    low = to_entry(_page("CC0", height=240))
    long = to_entry(_page("CC0", seconds="900"))
    assert select([ok, big, low, long], max_mb=40, min_height=480, min_s=5, max_s=300) == [ok]


def test_attribution_and_safe_file_name():
    e = to_entry(_page("CC BY-SA 4.0"))
    assert "by Jane & Co, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0)" in attribution([e])
    assert local_name(e) == "Some_road_clip.webm"


def test_only_https_wikimedia_urls_are_opened():
    import pytest
    from demo_videos import _get

    for url in ("file:///etc/passwd", "http://upload.wikimedia.org/x", "https://evil.example/x"):
        with pytest.raises(ValueError):
            _get(url)
