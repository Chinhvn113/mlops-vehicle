from ml.pipeline.gate import evaluate_gate

GATE = {"min_map50": 0.3, "max_regression": 0.02, "max_latency_p95_ms": 400}


def test_passes_without_champion():
    r = evaluate_gate({"map50": 0.5, "latency_p95_ms": 100}, GATE, "map50")
    assert r.passed and not r.compared_to_champion


def test_below_floor_rejected():
    r = evaluate_gate({"map50": 0.2, "latency_p95_ms": 100}, GATE, "map50")
    assert not r.passed and "map50" in r.reasons[0]


def test_latency_rejected():
    r = evaluate_gate({"map50": 0.5, "latency_p95_ms": 900}, GATE, "map50")
    assert not r.passed and "latency" in r.reasons[0]


def test_small_regression_allowed():
    r = evaluate_gate({"map50": 0.49, "latency_p95_ms": 100}, GATE, "map50", {"map50": 0.50})
    assert r.passed and r.compared_to_champion


def test_large_regression_rejected():
    r = evaluate_gate({"map50": 0.40, "latency_p95_ms": 100}, GATE, "map50", {"map50": 0.50})
    assert not r.passed and "regressed" in r.reasons[0]


def test_not_comparable_uses_floor_only():
    r = evaluate_gate({"map50": 0.40, "latency_p95_ms": 100}, GATE, "map50", {"map50": 0.9}, comparable=False)
    assert r.passed and not r.compared_to_champion


def test_missing_metric_rejected():
    r = evaluate_gate({"latency_p95_ms": 100}, GATE, "map50")
    assert not r.passed


def test_must_beat_production():
    gate = {**GATE, "production_margin": 0.0}
    better = evaluate_gate({"map50": 0.62, "latency_p95_ms": 100}, gate, "map50", production={"map50": 0.55})
    assert better.passed and better.compared_to_production
    worse = evaluate_gate({"map50": 0.41, "latency_p95_ms": 100}, gate, "map50", production={"map50": 0.55})
    assert not worse.passed and "production" in worse.reasons[0]
