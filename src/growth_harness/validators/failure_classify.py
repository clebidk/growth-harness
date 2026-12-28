"""Classify collection failures so they are never counted as 'not named'."""

from __future__ import annotations

import re
from typing import Any

from growth_harness.textutil import straighten
from growth_harness.validators.result import CheckResult

FAILURE_CLASSES = (
    "timeout",
    "refusal",
    "captcha",
    "empty",
    "truncated",
    "error",
    "wrong_company",
    "not_shown",
)

# What to record when Google shows results without an AI Overview. It is a real outcome, not a
# broken collection: nobody could be named, so it is counted apart from failures and misses.
NOT_SHOWN = "no overview shown"

TIMEOUT_PATTERNS = [
    r"\btimeout\b",
    r"timed out",
    r"took too long",
    r"deadline exceeded",
]
CAPTCHA_PATTERNS = [
    r"\bcaptcha\b",
    r"verify you are human",
    r"unusual traffic",
    r"are you a robot",
]
REFUSAL_PATTERNS = [
    r"\bi can(?:no|')t help with that\b",
    r"\bi(?:'m| am) unable to (?:help|assist|comply)\b",
    r"\bi cannot assist\b",
    r"\bi won't (?:help|answer)\b",
    r"\bagainst my (?:guidelines|policies)\b",
]
ERROR_PATTERNS = [
    r"something went wrong",
    r"rate limit",
    r"permission (?:denied|prompt)",
    r"please (?:log|sign) in",
    r"network error",
    r"\[collection error",
]
# An error page is short. A long answer that says "60-minute timeout" is about the product.
ERROR_PAGE_MAX_CHARS = 400
TRUNCATION_MARKERS = [
    r"\[truncated\]",
    r"\[cut off\]",
    r"\.\.\.\s*$",
]


def classify_answer(
    text: str | None,
    *,
    collector_error: str | None = None,
    confused_with_hit: bool = False,
) -> dict[str, Any]:
    if collector_error:
        folded_error = collector_error.casefold()
        if folded_error.strip(" .") == NOT_SHOWN:
            return _fail("not_shown", NOT_SHOWN)
        if "timeout" in folded_error or "timed out" in folded_error:
            return _fail("timeout", collector_error)
        if "captcha" in folded_error:
            return _fail("captcha", collector_error)
        return _fail("error", collector_error)

    if text is None or not str(text).strip():
        return _fail("empty", "empty output")

    raw = str(text)
    folded = straighten(raw).casefold()

    short = len(raw) <= ERROR_PAGE_MAX_CHARS
    if short and _matches(folded, TIMEOUT_PATTERNS):
        return _fail("timeout", "timeout language in output")
    if short and _matches(folded, CAPTCHA_PATTERNS):
        return _fail("captcha", "captcha or bot-check language in output")
    if _matches(folded, REFUSAL_PATTERNS):
        return _fail("refusal", "refusal language in output")
    if short and _matches(folded, ERROR_PATTERNS):
        return _fail("error", "error or login language in output")
    if _is_truncated(raw):
        return _fail("truncated", "truncated or cut-off output")
    if confused_with_hit:
        return _fail("wrong_company", "answer is about a same-name company")
    return {
        "is_failure": False,
        "failure_class": None,
        "reason": None,
        "counts_as_not_named": False,
    }


def classify_record(answer: dict[str, Any], brand: dict[str, Any] | None = None) -> dict[str, Any]:
    confused = False
    if brand and answer.get("raw_text"):
        from growth_harness.textutil import contains_phrase, mentions_brand

        text = answer["raw_text"]
        named_other = any(
            contains_phrase(text, other["name"]) for other in brand.get("confused_with", [])
        )
        confused = named_other and not mentions_brand(text, brand)
    result = classify_answer(
        answer.get("raw_text"),
        collector_error=answer.get("collection_error"),
        confused_with_hit=confused,
    )
    result["answer_id"] = answer.get("id")
    return result


def check_failures_not_scored_as_absent(
    answers: list[dict[str, Any]],
    scores: list[dict[str, Any]],
) -> CheckResult:
    score_by_id = {score["answer_id"]: score for score in scores}
    errors: list[str] = []
    classified = []
    for answer in answers:
        result = classify_record(answer)
        classified.append(result)
        if result["is_failure"]:
            score = score_by_id.get(answer["id"])
            if score and score.get("eligible_for_visibility", True):
                errors.append(
                    f"{answer['id']}: collection failure {result['failure_class']} "
                    "was treated as a visibility answer"
                )
            if answer.get("state") not in {"failed", "pending"}:
                errors.append(
                    f"{answer['id']}: collection failure must use state failed, "
                    f"not {answer.get('state')}"
                )
    return CheckResult(
        "failure-classify",
        not errors,
        errors,
        details={"classified": classified},
    )


def _fail(failure_class: str, reason: str) -> dict[str, Any]:
    return {
        "is_failure": True,
        "failure_class": failure_class,
        "reason": reason,
        "counts_as_not_named": False,
    }


def _matches(folded: str, patterns: list[str]) -> bool:
    return any(re.search(pattern, folded) for pattern in patterns)


def _is_truncated(text: str) -> bool:
    stripped = text.strip()
    if any(re.search(pattern, stripped, flags=re.IGNORECASE) for pattern in TRUNCATION_MARKERS):
        # A trailing ellipsis on a long finished answer is not enough by itself
        # unless the answer is also short or ends mid-list.
        if re.search(r"\[(truncated|cut off)\]", stripped, flags=re.IGNORECASE):
            return True
        if len(stripped) < 80 and stripped.endswith("..."):
            return True
    if len(stripped) < 40 and not re.search(r"[.!?]$", stripped):
        return True
    if re.search(r"(?:^|\n)\s*\d+\.\s+\S+$", stripped) and len(stripped) < 120:
        return True
    return False
