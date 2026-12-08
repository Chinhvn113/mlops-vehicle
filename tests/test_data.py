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
