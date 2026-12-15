from ml.data.video_frames import PLAN, plan


def test_test_split_is_the_demo_clip():
    test = [t for split, t, _ in plan(2093.0) if split == "test"]
    assert min(test) == 1110 and max(test) < 1175  # 18:30-19:35, the stretch the demo plays
    assert len(test) == 65


def test_no_training_frame_near_the_test_clip():
    frames = plan(2093.0)
    test = [t for split, t, _ in frames if split == "test"]
    for split, t, _ in frames:
        if split != "test":
            assert all(abs(t - u) >= 30 for u in test), (split, t)


def test_every_test_frame_has_a_night_copy():
    assert all(night for split, _, night in plan(2093.0) if split == "test")
    assert PLAN["train"]["night_every"] > 1  # only part of the training frames are darkened
