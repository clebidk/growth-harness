"""Tie shipped fixes to the change in the answers they targeted, between two runs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from growth_harness.store import Store

METRICS = ("mentioned", "recommended", "cited", "first_place")
Key = tuple[str, str, str, str]


def _key(answer: dict[str, Any]) -> Key:
    return (answer["prompt_id"], answer["engine"], answer["surface"], answer["location"])


def _scores_by_key(store: Store, run_id: str) -> dict[Key, list[dict[str, Any]]]:
    keys = {answer["id"]: _key(answer) for answer in store.list_answers(run_id)}
    grouped: dict[Key, list[dict[str, Any]]] = {}
    for score in store.list_scores(run_id):
        if score["eligible_for_visibility"]:
            grouped.setdefault(keys[score["answer_id"]], []).append(score)
    return grouped


def _compare(before: dict, after: dict, keys: set[Key]) -> dict[str, Any]:
    old = [score for key in keys for score in before[key]]
    new = [score for key in keys for score in after[key]]
    result: dict[str, Any] = {"n_before": len(old), "n_after": len(new)}
    if old and new:
        for metric in METRICS:
            a = sum(score[metric] for score in old) / len(old)
            b = sum(score[metric] for score in new) / len(new)
            result[metric] = {"before": round(a, 4), "after": round(b, 4), "delta": round(b - a, 4)}
    return result


def attribute(store: Store, before_run_id: str, after_run_id: str) -> dict[str, Any]:
    """Compare targeted answers with untargeted ones. Only pairs scored in both runs count."""
    runs = []
    for run_id in (before_run_id, after_run_id):
        run = store.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        if run["status"] != "completed":
            raise ValueError(f"{run_id} is {run['status']}; attribution needs completed runs")
        runs.append(run)
    if any(runs[0][field] != runs[1][field] for field in ("prompt_set_id", "prompt_set_version")):
        raise ValueError("runs use different prompt sets and cannot be compared")
    if runs[0].get("baseline") != runs[1].get("baseline"):
        raise ValueError("runs belong to different baselines and cannot be compared")

    before = _scores_by_key(store, before_run_id)
    after = _scores_by_key(store, after_run_id)
    shared = set(before) & set(after)
    window_start = datetime.fromisoformat(runs[0]["finished_at"])
    window_end = datetime.fromisoformat(runs[1]["started_at"])

    targeted: set[Key] = set()
    fixes, skipped = [], []
    for entry in store.list_shipped():
        if not window_start <= datetime.fromisoformat(entry["shipped_at"]) <= window_end:
            skipped.append({"shipped_id": entry["id"], "reason": "not shipped between the two runs"})
            continue
        answers = [store.get_answer(answer_id) for answer_id in entry.get("answer_ids") or []]
        keys = {_key(answer) for answer in answers if answer} & shared
        if not keys:
            skipped.append({"shipped_id": entry["id"], "reason": "no targeted answer scored in both runs"})
            continue
        targeted |= keys
        fixes.append(
            {
                "shipped_id": entry["id"],
                "fix_id": entry["fix_id"],
                "approval_id": entry["approval_id"],
                "targets": sorted(keys),
                **_compare(before, after, keys),
            }
        )
    return {
        "before_run": before_run_id,
        "after_run": after_run_id,
        "fixes": fixes,
        "untargeted": _compare(before, after, shared - targeted),
        "skipped": skipped,
        "note": "Association, not proof of cause. Compare each delta with 'untargeted' and the noise floor.",
    }
