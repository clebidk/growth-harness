"""Calibrate a scorer against the expanded labelled set and list every disagreement."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from growth_harness.evals.metrics import cohens_kappa, exact_agreement, precision_recall
from growth_harness.paths import golden_dir
from growth_harness.schema import load_json

DIMENSIONS = ("mentioned", "recommended", "cited", "first_place", "vendorless")


def calibrate(
    scorer,
    brand: dict[str, Any],
    prompt_set: dict[str, Any],
    *,
    golden: Path | None = None,
) -> dict[str, Any]:
    root = golden or golden_dir()
    dataset = load_json(root / "calibration_dataset.json")
    labels = {row["id"]: row for row in load_json(root / "calibration_labels.json")["labels"]}
    prompts = {prompt["id"]: prompt for prompt in prompt_set["prompts"]}
    pairs: dict[str, list[tuple[bool, bool]]] = {dim: [] for dim in DIMENSIONS}
    disagreements: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for item in dataset["answers"]:
        label = labels[item["id"]]
        if label["is_failure"]:
            continue  # failure detection is deterministic and covered by the golden set
        answer = {**item, "run_id": dataset["run_id"], "state": "collected"}
        try:
            score = scorer(answer, brand, prompts.get(item["prompt_id"]))
        except Exception as exc:  # one refusal or bad reply must not discard paid results
            errors.append({"id": item["id"], "error": f"{type(exc).__name__}: {exc}"})
            continue
        wrong = {}
        for dim in DIMENSIONS:
            predicted, reference = bool(score[dim]), bool(label[dim])
            pairs[dim].append((predicted, reference))
            if predicted != reference:
                wrong[dim] = {"predicted": predicted, "reference": reference}
        predicted_set = sorted(score["competitors_recommended"])
        reference_set = sorted(label["competitors_recommended"])
        if predicted_set != reference_set:
            wrong["competitors_recommended"] = {"predicted": predicted_set, "reference": reference_set}
        if wrong:
            disagreements.append({"id": item["id"], "case": item["case"], "wrong": wrong})

    dimensions = {}
    for dim, dim_pairs in pairs.items():
        if not dim_pairs:
            continue
        dimensions[dim] = {
            "agreement": exact_agreement(dim_pairs),
            "kappa": cohens_kappa(dim_pairs),
            **precision_recall(dim_pairs),
            "false_positives": sum(p and not r for p, r in dim_pairs),
            "false_negatives": sum(r and not p for p, r in dim_pairs),
        }
    return {
        "n": len(pairs["mentioned"]),
        "errors": errors,
        "dimensions": dimensions,
        "disagreements": disagreements,
    }
