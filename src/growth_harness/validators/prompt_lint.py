"""Prompt-set lint: banned words, brand mentions, frozen ids, cohort mix."""

from __future__ import annotations

from typing import Any

from growth_harness.schema import validate_instance
from growth_harness.textutil import brand_names, contains_phrase
from growth_harness.validators.result import CheckResult

DEFAULT_MIX = {"commercial": 0.60, "problem": 0.30, "branded": 0.10}
DEFAULT_TOLERANCE = 0.05


def lint_prompt_set(
    prompt_set: dict[str, Any],
    brand: dict[str, Any],
    previous: dict[str, Any] | None = None,
    mix_tolerance: float = DEFAULT_TOLERANCE,
) -> CheckResult:
    errors: list[str] = []
    warnings: list[str] = []
    errors.extend(f"schema: {msg}" for msg in validate_instance("prompt_set", prompt_set))
    errors.extend(f"brand schema: {msg}" for msg in validate_instance("brand", brand))
    if errors:
        return CheckResult("prompt-lint", False, errors)

    prompts = prompt_set["prompts"]
    ids = [prompt["id"] for prompt in prompts]
    if len(ids) != len(set(ids)):
        errors.append("duplicate prompt ids in the set")

    names = brand_names(brand)
    banned = list(prompt_set.get("banned_job_words") or brand.get("banned_job_words") or [])

    for prompt in prompts:
        text = prompt["text"]
        cohort = prompt["cohort"]
        bucket = prompt["mix_bucket"]
        if cohort == "branded" and bucket != "branded":
            errors.append(f"{prompt['id']}: branded cohort must use mix_bucket branded")
        if cohort != "branded" and bucket == "branded":
            errors.append(f"{prompt['id']}: discovery prompt cannot use mix_bucket branded")
        if cohort == "job" and bucket != "problem":
            errors.append(f"{prompt['id']}: job cohort must use mix_bucket problem")
        if cohort != "branded":
            for name in names:
                if contains_phrase(text, name):
                    errors.append(
                        f"{prompt['id']}: discovery prompt mentions brand or alias {name!r}"
                    )
            if not prompt.get("capability_ids"):
                errors.append(f"{prompt['id']}: discovery prompt is not pinned to a capability")
        if cohort == "job":
            for word in banned:
                if contains_phrase(text, word):
                    errors.append(f"{prompt['id']}: job prompt contains banned word {word!r}")

    mix = _mix_shares(prompts)
    for bucket, target in DEFAULT_MIX.items():
        share = mix["shares"][bucket]
        if abs(share - target) > mix_tolerance:
            errors.append(
                f"mix {bucket} is {share:.0%} ({mix['counts'][bucket]} of {mix['total']}); "
                f"target {target:.0%} ± {mix_tolerance:.0%}"
            )

    if previous is not None:
        errors.extend(_frozen_id_errors(previous, prompt_set))

    details = {"mix": mix, "prompt_count": len(prompts)}
    return CheckResult("prompt-lint", not errors, errors, warnings, details)


def _mix_shares(prompts: list[dict[str, Any]]) -> dict[str, Any]:
    counts = {"commercial": 0, "problem": 0, "branded": 0}
    for prompt in prompts:
        counts[prompt["mix_bucket"]] += 1
    total = len(prompts) or 1
    shares = {bucket: counts[bucket] / total for bucket in counts}
    return {"counts": counts, "shares": shares, "total": len(prompts)}


def _frozen_id_errors(previous: dict[str, Any], current: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    prev_map = {prompt["id"]: prompt["text"] for prompt in previous["prompts"]}
    curr_map = {prompt["id"]: prompt["text"] for prompt in current["prompts"]}
    if previous.get("frozen") or current.get("frozen"):
        for prompt_id, text in prev_map.items():
            if prompt_id not in curr_map:
                errors.append(f"frozen id {prompt_id} was removed")
            elif curr_map[prompt_id] != text:
                errors.append(f"frozen id {prompt_id} changed text")
        if current["version"] < previous["version"]:
            errors.append("prompt set version went backwards")
        if current["version"] == previous["version"] and curr_map != prev_map:
            errors.append("frozen version reused with different prompt contents")
    else:
        for prompt_id, text in prev_map.items():
            if prompt_id in curr_map and curr_map[prompt_id] != text:
                errors.append(
                    f"id {prompt_id} changed text; frozen ids must keep identical wording"
                )
    return errors
