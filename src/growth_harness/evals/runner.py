"""Replay the golden set against the baseline scorer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from growth_harness.evals.metrics import cohens_kappa, exact_agreement, precision_recall
from growth_harness.paths import golden_dir
from growth_harness.schema import load_json
from growth_harness.scoring.baseline import score_answer
from growth_harness.validators.failure_classify import classify_answer

DIMENSIONS = ("mentioned", "recommended", "cited")


def run_golden_evals(
    brand: dict[str, Any],
    prompt_set: dict[str, Any],
    *,
    golden: Path | None = None,
    min_agreement: float = 0.9,
    min_kappa: float = 0.8,
    scorer=score_answer,
    dataset_name: str = "dataset.json",
    labels_name: str = "labels.json",
) -> dict[str, Any]:
    root = golden or golden_dir()
    dataset = load_json(root / dataset_name)
    labels = {row["id"]: row for row in load_json(root / labels_name)["labels"]}
    prompts = {prompt["id"]: prompt for prompt in prompt_set["prompts"]}

    rows: list[dict[str, Any]] = []
    dim_pairs: dict[str, list[tuple[bool, bool]]] = {dim: [] for dim in DIMENSIONS}
    failure_pairs: list[tuple[bool, bool]] = []
    exact_items: list[tuple[tuple, tuple]] = []

    for item in dataset["answers"]:
        label = labels[item["id"]]
        answer = {
            "id": item["id"],
            "run_id": dataset["run_id"],
            "engine": item["engine"],
            "surface": item["surface"],
            "location": item["location"],
            "prompt_id": item["prompt_id"],
            "sample": item["sample"],
            "state": "collected",
            "raw_text": item.get("raw_text"),
            "cited_urls": item.get("cited_urls") or [],
            "collection_error": item.get("collection_error"),
        }
        classification = classify_answer(
            answer.get("raw_text"),
            collector_error=answer.get("collection_error"),
        )
        prompt = prompts.get(item["prompt_id"])
        score = scorer(answer, brand, prompt)
        predicted_failure = classification["is_failure"]
        failure_pairs.append((predicted_failure, bool(label["is_failure"])))

        predicted_tuple = (
            predicted_failure,
            bool(score["mentioned"]) if not predicted_failure else False,
            bool(score["recommended"]) if not predicted_failure else False,
            bool(score["cited"]) if not predicted_failure else False,
        )
        reference_tuple = (
            bool(label["is_failure"]),
            bool(label["mentioned"]),
            bool(label["recommended"]),
            bool(label["cited"]),
        )
        exact_items.append((predicted_tuple, reference_tuple))

        if not label["is_failure"]:
            for dim in DIMENSIONS:
                dim_pairs[dim].append((bool(score[dim]), bool(label[dim])))

        rows.append(
            {
                "id": item["id"],
                "case": item.get("case"),
                "predicted_failure": predicted_failure,
                "predicted": {
                    "mentioned": score["mentioned"],
                    "recommended": score["recommended"],
                    "cited": score["cited"],
                    "failure_class": classification["failure_class"],
                },
                "reference": label,
                "match": predicted_tuple == reference_tuple,
            }
        )

    dimensions = {}
    kappas = []
    agreements = []
    for dim, pairs in dim_pairs.items():
        agreement = exact_agreement(pairs)
        kappa = cohens_kappa(pairs)
        pr = precision_recall(pairs)
        dimensions[dim] = {"agreement": agreement, "kappa": kappa, **pr}
        kappas.append(kappa)
        agreements.append(agreement)

    failure_agreement = exact_agreement(failure_pairs)
    overall_agreement = exact_agreement(exact_items)
    overall_kappa = cohens_kappa(
        [(str(left), str(right)) for left, right in exact_items]
    )
    min_dim_agreement = min(agreements) if agreements else 0.0
    min_dim_kappa = min(kappas) if kappas else 0.0
    ok = (
        overall_agreement >= min_agreement
        and min_dim_agreement >= min_agreement
        and failure_agreement >= min_agreement
        and min_dim_kappa >= min_kappa
        and all(row["match"] for row in rows)
    )
    return {
        "ok": ok,
        "n": len(rows),
        "overall_agreement": overall_agreement,
        "overall_kappa": overall_kappa,
        "failure_agreement": failure_agreement,
        "dimensions": dimensions,
        "thresholds": {"min_agreement": min_agreement, "min_kappa": min_kappa},
        "rows": rows,
    }
