"""Tally mention, recommendation, and citation rates with explicit denominators."""

from __future__ import annotations

from collections import Counter
from typing import Any

from growth_harness.validators.result import CheckResult

HEADLINE_FLOOR = 30


def tally_scores(
    answers: list[dict[str, Any]],
    scores: list[dict[str, Any]],
    prompts: list[dict[str, Any]],
    *,
    headline_floor: int = HEADLINE_FLOOR,
) -> CheckResult:
    prompt_by_id = {prompt["id"]: prompt for prompt in prompts}
    score_by_answer = {score["answer_id"]: score for score in scores}
    errors: list[str] = []

    eligible: list[tuple[dict[str, Any], dict[str, Any]]] = []
    excluded_branded = 0
    excluded_failures = 0
    not_shown: list[dict[str, Any]] = []

    for answer in answers:
        prompt = prompt_by_id.get(answer["prompt_id"])
        if prompt is None:
            errors.append(f"{answer['id']}: unknown prompt_id {answer['prompt_id']}")
            continue
        if answer.get("failure_class") == "not_shown":
            if prompt["cohort"] == "branded" or prompt["mix_bucket"] == "branded":
                excluded_branded += 1
            else:
                not_shown.append(answer)
            continue
        if answer.get("state") == "failed" or answer.get("failure_class"):
            excluded_failures += 1
            continue
        if prompt["cohort"] == "branded" or prompt["mix_bucket"] == "branded":
            excluded_branded += 1
            continue
        score = score_by_answer.get(answer["id"])
        if score is None:
            errors.append(f"{answer['id']}: collected discovery answer has no score")
            continue
        if score.get("eligible_for_visibility") is False:
            excluded_failures += 1
            continue
        eligible.append((answer, score))

    denom = len(eligible)
    mentioned = sum(1 for _, score in eligible if score["mentioned"])
    recommended = sum(1 for _, score in eligible if score["recommended"])
    cited = sum(1 for _, score in eligible if score["cited"])
    first_place = sum(1 for _, score in eligible if score.get("first_place"))
    vendorless = sum(1 for _, score in eligible if score.get("vendorless"))

    engines_citing = sorted(
        {answer["engine"] for answer, score in eligible if score["cited"]}
    )
    citation_share = (cited / denom) if denom else 0.0
    headline_ok = (
        denom >= headline_floor
        and cited >= 3
        and citation_share >= 0.03
        and len(engines_citing) >= 2
    )

    surfaces = sorted({answer["surface"] for answer, _ in eligible})
    blockers = _headline_blockers(denom, cited, citation_share, engines_citing, headline_floor)
    if len(surfaces) > 1:
        blockers.append(f"totals mix surfaces ({', '.join(surfaces)}); read by_series instead")

    details = {
        "eligible_answers": denom,
        "excluded_branded": excluded_branded,
        "excluded_failures": excluded_failures,
        "overview_not_shown": len(not_shown),
        "mention": _rate(mentioned, denom),
        "recommendation": _rate(recommended, denom),
        "citation": _rate(cited, denom),
        "first_place": _rate(first_place, denom),
        "vendorless": _rate(vendorless, denom),
        "engines_citing_brand": engines_citing,
        "headline_rank_allowed": headline_ok and len(surfaces) < 2,
        "headline_floor": headline_floor,
        "headline_blockers": blockers,
        "by_series": _by_series(eligible, not_shown),
    }
    return CheckResult("score-tally", not errors, errors, details=details)


def _by_series(
    eligible: list[tuple[dict[str, Any], dict[str, Any]]], not_shown: list[dict[str, Any]]
) -> dict[str, Any]:
    """Rates per assistant. AI Overviews also say how many questions showed an overview at all."""
    groups: dict[str, list[dict[str, Any]]] = {}
    hidden = Counter(f"{answer['engine']}:{answer['surface']}" for answer in not_shown)
    for name in hidden:
        groups[name] = []
    for answer, score in eligible:
        groups.setdefault(f"{answer['engine']}:{answer['surface']}", []).append(score)
    series = {
        name: {
            label: _rate(sum(1 for score in scores if score[field]), len(scores))
            for label, field in (("mention", "mentioned"), ("recommendation", "recommended"), ("citation", "cited"))
        }
        for name, scores in sorted(groups.items())
    }
    for name, rates in series.items():
        if name.endswith(":ai_overviews"):
            shown = len(groups[name])
            rates["shown"] = _rate(shown, shown + hidden[name])
    return series


def _rate(count: int, denom: int) -> dict[str, Any]:
    return {
        "count": count,
        "denominator": denom,
        "rate": (count / denom) if denom else None,
        "label": f"{count} of {denom}",
    }


def _headline_blockers(
    denom: int,
    cited: int,
    citation_share: float,
    engines_citing: list[str],
    floor: int,
) -> list[str]:
    blockers = []
    if denom < floor:
        blockers.append(f"eligible answers {denom} < {floor}")
    if cited < 3:
        blockers.append(f"answers citing the brand {cited} < 3")
    if citation_share < 0.03:
        blockers.append(f"citation share {citation_share:.1%} < 3%")
    if len(engines_citing) < 2:
        blockers.append(f"citations on {len(engines_citing)} engine(s) < 2")
    return blockers
