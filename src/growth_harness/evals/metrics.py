"""Agreement metrics for golden eval replay."""

from __future__ import annotations

from typing import Iterable


def exact_agreement(pairs: Iterable[tuple[object, object]]) -> float:
    items = list(pairs)
    if not items:
        return 0.0
    return sum(1 for left, right in items if left == right) / len(items)


def precision_recall(pairs: Iterable[tuple[bool, bool]]) -> dict[str, float]:
    """pairs are (predicted, reference)."""
    tp = fp = fn = tn = 0
    for predicted, reference in pairs:
        if predicted and reference:
            tp += 1
        elif predicted and not reference:
            fp += 1
        elif not predicted and reference:
            fn += 1
        else:
            tn += 1
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    return {
        "precision": precision,
        "recall": recall,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def cohens_kappa(pairs: Iterable[tuple[object, object]]) -> float:
    items = list(pairs)
    n = len(items)
    if n == 0:
        return 0.0
    labels = sorted({label for pair in items for label in pair}, key=lambda value: str(value))
    if len(labels) == 1:
        return 1.0
    observed = sum(1 for left, right in items if left == right) / n
    expected = 0.0
    for label in labels:
        p_left = sum(1 for left, _ in items if left == label) / n
        p_right = sum(1 for _, right in items if right == label) / n
        expected += p_left * p_right
    if expected == 1.0:
        return 1.0
    return (observed - expected) / (1.0 - expected)
