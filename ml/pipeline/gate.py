"""Quality gate: decide whether a challenger may become champion. Pure function, unit-tested."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class GateResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    compared_to_champion: bool = False
    compared_to_production: bool = False


def evaluate_gate(
    challenger: dict[str, float],
    gate: dict[str, float],
    primary_metric: str,
    champion: dict[str, float] | None = None,
    comparable: bool = True,
    production: dict[str, float] | None = None,
) -> GateResult:
    """``gate`` keys: ``min_<metric>``, ``max_regression``, ``max_latency_p95_ms``.

    ``comparable`` must be False when the champion used another task or test set; then
    only absolute thresholds apply (a new baseline is being established).
    ``production``: metrics of the model being served (possibly another module), measured on the
    same test set; the challenger must beat it by ``production_margin`` (default 0).
    """
    reasons: list[str] = []

    for key, threshold in gate.items():
        if key.startswith("min_"):
            metric = key[4:]
            value = challenger.get(metric)
            if value is None:
                reasons.append(f"metric {metric} missing")
            elif value < threshold:
                reasons.append(f"{metric}={value:.4f} < min {threshold:.4f}")

    max_latency = gate.get("max_latency_p95_ms")
    latency = challenger.get("latency_p95_ms")
    if max_latency is not None and latency is not None and latency > max_latency:
        reasons.append(f"latency_p95_ms={latency:.1f} > max {max_latency:.1f}")

    compared = False
    if champion and comparable and primary_metric in champion:
        compared = True
        allowed = gate.get("max_regression", 0.0)
        delta = challenger.get(primary_metric, 0.0) - champion[primary_metric]
        if delta < -allowed:
            reasons.append(
                f"{primary_metric} regressed by {-delta:.4f} vs champion "
                f"({champion[primary_metric]:.4f}); allowed {allowed:.4f}"
            )

    vs_prod = False
    if production and primary_metric in production:
        vs_prod = True
        margin = gate.get("production_margin", 0.0)
        value, served = challenger.get(primary_metric, 0.0), production[primary_metric]
        if value <= served + margin:
            reasons.append(f"{primary_metric}={value:.4f} not above production {served:.4f} (+{margin:.4f})")
    return GateResult(
        passed=not reasons, reasons=reasons, compared_to_champion=compared, compared_to_production=vs_prod
    )
