from ml.data.make_dataset import CLASSES, MANIFEST, load_manifest, tiny_subset
from ml.data.validate import validate_manifest
from ml.pipeline.ct import test_set_hash as compute_test_set_hash


def test_committed_manifest_is_valid():
    manifest = load_manifest()
    assert manifest["classes"] == CLASSES
    assert validate_manifest(manifest) == []
    splits = {e["split"] for e in manifest["images"]}
    assert splits == {"train", "val", "test"}


def test_test_split_is_fixed_size_fraction():
    images = load_manifest()["images"]
    n_test = sum(e["split"] == "test" for e in images)
    assert n_test >= 50


def test_tiny_subset_covers_all_splits():
    sub = tiny_subset(load_manifest()["images"], 20)
    assert len(sub) == 20
    assert {e["split"] for e in sub} == {"train", "val", "test"}


def test_test_set_hash_stable():
    assert compute_test_set_hash(MANIFEST) == compute_test_set_hash(MANIFEST)


def _tiny_files(tmp_path, n_pool=3):
    import json

    manifest = load_manifest()
    pool = json.loads((MANIFEST.parent / "pool.json").read_text(encoding="utf-8"))
    pool["batches"] = [{**b, "images": b["images"][:n_pool]} for b in pool["batches"][:2]]
    m, p = tmp_path / "manifest.json", tmp_path / "pool.json"
    m.write_text(json.dumps(manifest), encoding="utf-8")
    p.write_text(json.dumps(pool), encoding="utf-8")
    return m, p


def test_add_batch_night_to_test_split(tmp_path):
    from ml.data.make_dataset import main

    m, p = _tiny_files(tmp_path)
    before = compute_test_set_hash(m)
    known = {e["id"] for e in load_manifest(m)["images"]}
    main(["add-batch", "--split", "test", "--variant", "night", "--manifest", str(m), "--pool", str(p)])
    manifest = load_manifest(m)
    added = [e for e in manifest["images"] if e["id"] not in known]
    assert len(added) == 3
    assert {e["split"] for e in added} == {"test"}
    assert all(e["batch"].endswith("-night") for e in added)
    assert validate_manifest(manifest) == []
    assert compute_test_set_hash(m) != before


def test_base_test_set_hash_unchanged_by_variant_support(tmp_path):
    # champion comparability: the committed (all-normal) test set keeps its pre-variant hash
    import hashlib
    import json

    # (independent of the committed data, which may already contain derived variants)
    manifest = load_manifest()
    manifest["images"] = [e for e in manifest["images"] if e.get("variant", "normal") == "normal"]
    plain = tmp_path / "manifest.json"
    plain.write_text(json.dumps(manifest), encoding="utf-8")
    legacy = sorted((e["id"], e["sha256"]) for e in manifest["images"] if e["split"] == "test")
    assert compute_test_set_hash(plain) == hashlib.sha256(json.dumps(legacy).encode()).hexdigest()[:16]


def test_night_variant_is_deterministic_and_darker(tmp_path):
    from PIL import Image

    from ml.data.make_dataset import apply_variant

    src = tmp_path / "src.jpg"
    Image.new("RGB", (64, 48), (200, 180, 160)).save(src)
    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    apply_variant(src, a, "night", 7)
    apply_variant(src, b, "night", 7)
    assert a.read_bytes() == b.read_bytes()
    with Image.open(a) as im:
        assert sum(im.convert("L").getdata()) / (64 * 48) < 60
