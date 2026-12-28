"""Deterministic baseline scorer. Reads answers; never executes them."""

from __future__ import annotations

import re
from typing import Any

from growth_harness.scoring.untrusted import strip_instruction_lines
from growth_harness.textutil import (
    brand_names,
    contains_exact_name,
    contains_phrase,
    domain_cited,
    exact_name_pattern,
    mentions_brand,
    straighten,
    strip_urls,
)
from growth_harness.validators.failure_classify import classify_answer

# The scoring version clients lock. Change it whenever the same answer could be scored
# differently; tests/test_scoring_version.py fails until that has been decided.
SCORER_ID = "baseline-v2"

RECOMMEND_CUES = [
    r"\brecommend(?:ed|s)?\b",
    r"\btop pick\b",
    r"\bbest (?:choice|option|buy)\b",
    r"\bgo with\b",
    r"\bi would (?:buy|choose|pick)\b",
    r"\bstart with\b",
    r"\bmy pick\b",
]
NEGATIVE_CUES = [
    r"\bwould not recommend\b",
    r"\bdo not recommend\b",
    r"\bdon't recommend\b",
    r"\bavoid\b",
    r"\bskip\b",
    r"\boverpriced\b",
    r"\bnot worth\b",
]


def score_answer(
    answer: dict[str, Any],
    brand: dict[str, Any],
    prompt: dict[str, Any] | None = None,
) -> dict[str, Any]:
    classification = classify_answer(
        answer.get("raw_text"),
        collector_error=answer.get("collection_error"),
    )
    branded = bool(prompt and (prompt.get("cohort") == "branded" or prompt.get("mix_bucket") == "branded"))
    if classification["is_failure"]:
        return {
            "answer_id": answer["id"],
            "run_id": answer["run_id"],
            "mentioned": False,
            "recommended": False,
            "cited": False,
            "position": None,
            "first_place": False,
            "vendorless": False,
            "competitors_recommended": [],
            "searched_or_memory": None,
            "same_name_company": classification["failure_class"] == "wrong_company",
            "eligible_for_visibility": False,
            "scorer": SCORER_ID,
            "notes": f"collection failure: {classification['failure_class']}",
        }

    raw = answer.get("raw_text") or ""
    text = straighten(strip_instruction_lines(raw))
    urls = list(answer.get("cited_urls") or [])
    urls.extend(re.findall(r"https?://\S+", raw))

    mentioned = mentions_brand(text, brand)
    cited = domain_cited(urls, brand.get("domains") or [])
    competitors = _competitors_recommended(text, brand)
    recommended = _brand_recommended(text, brand) if mentioned else False
    position = _brand_position(text, brand) if recommended else None
    vendorless = not recommended and not competitors
    searched = "searched" if urls else "memory"

    return {
        "answer_id": answer["id"],
        "run_id": answer["run_id"],
        "mentioned": mentioned,
        "recommended": recommended,
        "cited": cited,
        "position": position,
        "first_place": bool(recommended and position == 1),
        "vendorless": vendorless,
        "competitors_recommended": competitors,
        "searched_or_memory": searched,
        "same_name_company": False,
        "eligible_for_visibility": not branded,
        "scorer": SCORER_ID,
        "notes": None,
    }


def _brand_recommended(text: str, brand: dict[str, Any]) -> bool:
    window = _windows_around_brand(text, brand)
    if not window:
        return False
    folded = window.casefold()
    if any(re.search(pattern, folded) for pattern in NEGATIVE_CUES):
        # Negative cue next to the brand overrides a generic recommend elsewhere
        # unless the brand is clearly the pick in a numbered list.
        if not _listed_as_pick(text, brand):
            return False
    if any(re.search(pattern, folded) for pattern in RECOMMEND_CUES):
        return True
    return _listed_as_pick(text, brand)


def _listed_as_pick(text: str, brand: dict[str, Any]) -> bool:
    for name in brand_names(brand):
        pattern = rf"(?:^|\n)\s*(?:1[\).\:]|first[,:]?)\s+.*{re.escape(name)}"
        if re.search(pattern, text, flags=re.IGNORECASE):
            return True
    return False


def _brand_position(text: str, brand: dict[str, Any]) -> int | None:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    ranked: list[str] = []
    for line in lines:
        match = re.match(r"(\d+)[\).\:]\s+(.*)", line)
        if match:
            ranked.append(match.group(2))
    if ranked:
        for index, item in enumerate(ranked, start=1):
            if mentions_brand(item, brand):
                return index
    if _brand_recommended(text, brand):
        return 1
    return None


def _windows_around_brand(text: str, brand: dict[str, Any], radius: int = 80) -> str:
    cleaned = strip_urls(text)
    folded = cleaned.casefold()
    chunks: list[str] = []
    for name in brand_names(brand):
        needle = name.casefold()
        start = 0
        while True:
            idx = folded.find(needle, start)
            if idx < 0:
                break
            left = max(0, idx - radius)
            right = min(len(cleaned), idx + len(name) + radius)
            chunks.append(cleaned[left:right])
            start = idx + len(needle)
    return " ".join(chunks)


def _competitors_recommended(text: str, brand: dict[str, Any]) -> list[str]:
    found: list[str] = []
    folded = text.casefold()
    recommendish = any(re.search(pattern, folded) for pattern in RECOMMEND_CUES) or bool(
        re.search(r"(?:^|\n)\s*\d+[\).\:]", text)
    )
    if not recommendish:
        # Still catch "X is the better buy"
        recommendish = "better buy" in folded or "better choice" in folded
    if not recommendish:
        return found
    for competitor in brand.get("seed_competitors") or []:
        name = competitor["name"]
        exact = bool(competitor.get("name_is_common_phrase"))
        named = contains_exact_name(text, name) if exact else contains_phrase(text, name)
        if named and name not in found:
            # Skip if the competitor is only warned against.
            window = _windows_around_name(text, name, exact=exact)
            if any(re.search(pattern, window.casefold()) for pattern in NEGATIVE_CUES):
                continue
            found.append(name)
    return found


def _windows_around_name(text: str, name: str, radius: int = 60, *, exact: bool = False) -> str:
    cleaned = strip_urls(text)
    if exact:
        match = re.search(exact_name_pattern(name), cleaned)
        idx = match.start() if match else -1
    else:
        idx = cleaned.casefold().find(name.casefold())
    if idx < 0:
        return ""
    return cleaned[max(0, idx - radius) : idx + len(name) + radius]
