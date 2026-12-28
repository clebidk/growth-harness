"""Noise floor from paired baseline runs."""

from __future__ import annotations

from typing import Any

from growth_harness.validators.result import CheckResult

METRICS = ("mention", "recommendation", "citation", "first_place")


def rate_of(tally: dict[str, Any], metric: str) -> float | None:
    block = tally.get(metric) or {}
    return block.get("rate")


def compute_noise_floor(
    baseline_a: dict[str, Any],
    baseline_b: dict[str, Any],
    current: dict[str, Any] | None = None,
    previous: dict[str, Any] | None = None,
) -> CheckResult:
    errors: list[str] = []
    floors: dict[str, Any] = {}
    for metric in METRICS:
        a = rate_of(baseline_a, metric)
        b = rate_of(baseline_b, metric)
        if a is None or b is None:
            errors.append(f"{metric}: baseline rates missing; cannot compute noise floor")
            continue
        noise = round(abs(a - b), 10)
        floors[metric] = {
            "baseline_a": a,
            "baseline_b": b,
            "noise_floor": noise,
            "baseline_a_label": (baseline_a.get(metric) or {}).get("label"),
            "baseline_b_label": (baseline_b.get(metric) or {}).get("label"),
        }

    comparisons: dict[str, Any] = {}
    if current is not None:
        reference = previous or baseline_b
        for metric in METRICS:
            if metric not in floors:
                continue
            now = rate_of(current, metric)
            before = rate_of(reference, metric)
            if now is None or before is None:
                errors.append(f"{metric}: current or previous rate missing")
                continue
            delta = round(now - before, 10)
            inside = abs(delta) <= floors[metric]["noise_floor"] + 1e-12
            comparisons[metric] = {
                "previous": before,
                "current": now,
                "delta": delta,
                "abs_delta": abs(delta),
                "inside_noise_floor": inside,
                "call_movement": not inside,
            }

    details = {
        "floors": floors,
        "comparisons": comparisons,
        "rule": "Movement inside the noise floor is not movement.",
    }
    return CheckResult("noise-floor", not errors, errors, details=details)
