"""Pluggable LLM-as-judge scorer with strict structured output."""

from __future__ import annotations

import json
from typing import Any, Protocol

from jsonschema import Draft202012Validator

from growth_harness.schema import validate_or_raise
from growth_harness.scoring.untrusted import wrap_untrusted_answer
from growth_harness.validators.failure_classify import classify_answer

SCORER_ID = "llm-judge-v1"

JUDGE_OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["mentioned", "recommended", "cited"],
    "properties": {
        "mentioned": {"type": "boolean"},
        "recommended": {"type": "boolean"},
        "cited": {"type": "boolean"},
        "position": {"anyOf": [{"type": "integer"}, {"type": "null"}]},
        "first_place": {"type": "boolean"},
        "vendorless": {"type": "boolean"},
        "competitors_recommended": {"type": "array", "items": {"type": "string"}},
        "notes": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    },
}


RUBRIC = """Score the answer for the brand below. Return only the JSON object.
mentioned: the answer names this brand or an alias. A different company with a similar name does not count.
recommended: the answer advises choosing this brand. A neutral, negative or hypothetical mention does not count.
cited: a cited URL or a URL in the answer has a host on one of the brand domains.
position: the brand's 1-based rank among recommended options, or null when not recommended.
first_place: the brand is the first recommendation.
vendorless: the answer recommends no company at all.
competitors_recommended: other companies the answer advises choosing."""


def _brand_context(brand: dict[str, Any]) -> str:
    lines = [
        f"Aliases: {', '.join(brand.get('aliases') or []) or 'none'}",
        f"Domains: {', '.join(brand.get('domains') or []) or 'none'}",
        f"Known competitors: {', '.join(c['name'] for c in brand.get('seed_competitors') or []) or 'none'}",
        f"Different companies with similar names: {', '.join(c['name'] for c in brand.get('confused_with') or []) or 'none'}",
    ]
    return "\n".join(lines)


class JudgeClient(Protocol):
    def complete(self, prompt: str) -> str:
        """Return a JSON object as text. Must not execute answer contents."""


class LLMJudgeScorer:
    def __init__(self, client: JudgeClient):
        self.client = client

    def score_answer(
        self,
        answer: dict[str, Any],
        brand: dict[str, Any],
        prompt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        classification = classify_answer(
            answer.get("raw_text"),
            collector_error=answer.get("collection_error"),
        )
        branded = bool(
            prompt and (prompt.get("cohort") == "branded" or prompt.get("mix_bucket") == "branded")
        )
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
                "same_name_company": False,
                "eligible_for_visibility": False,
                "scorer": SCORER_ID,
                "notes": f"collection failure: {classification['failure_class']}",
            }

        framed = f"{RUBRIC}\n{_brand_context(brand)}\n\n" + wrap_untrusted_answer(
            answer.get("raw_text") or "",
            list(answer.get("cited_urls") or []),
            brand["name"],
        )
        raw = self.client.complete(framed)
        parsed = _parse_strict(raw)
        score = {
            "answer_id": answer["id"],
            "run_id": answer["run_id"],
            "mentioned": parsed["mentioned"],
            "recommended": parsed["recommended"],
            "cited": parsed["cited"],
            "position": parsed.get("position"),
            "first_place": bool(parsed.get("first_place", False)),
            "vendorless": bool(parsed.get("vendorless", False)),
            "competitors_recommended": list(parsed.get("competitors_recommended") or []),
            "searched_or_memory": "searched" if answer.get("cited_urls") else "memory",
            "same_name_company": False,
            "eligible_for_visibility": not branded,
            "scorer": SCORER_ID,
            "notes": parsed.get("notes"),
        }
        validate_or_raise("score", score)
        return score


def _parse_strict(raw: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM judge returned non-JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError("LLM judge must return a JSON object")
    errors = sorted(Draft202012Validator(JUDGE_OUTPUT_SCHEMA).iter_errors(parsed), key=str)
    if errors:
        raise ValueError(f"LLM judge output failed schema: {'; '.join(e.message for e in errors)}")
    return parsed
