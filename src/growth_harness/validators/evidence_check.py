"""Every fix cites a valid numbered fact id, and owned fixes rank before third-party ones."""

from __future__ import annotations

from typing import Any

from growth_harness.schema import validate_instance
from growth_harness.validators.result import CheckResult

FACT_ID = __import__("re").compile(r"^fact-[0-9]{2,}$")

# Fixes that depend on someone else saying yes. Every other type is in the client's own hands.
THIRD_PARTY_TYPES = {"outreach", "community"}


def check_evidence(
    fixes: list[dict[str, Any]],
    facts: list[dict[str, Any]],
) -> CheckResult:
    errors: list[str] = []
    for fact in facts:
        errors.extend(f"fact schema {fact.get('id')}: {msg}" for msg in validate_instance("fact", fact))
    for fix in fixes:
        errors.extend(f"fix schema {fix.get('id')}: {msg}" for msg in validate_instance("fix", fix))

    fact_ids = {fact["id"] for fact in facts if "id" in fact}
    fact_numbers = {fact.get("number") for fact in facts}

    if facts:
        expected = set(range(1, len(facts) + 1))
        if fact_numbers != expected and None not in fact_numbers:
            errors.append(
                f"fact numbers must be contiguous starting at 1; got {sorted(n for n in fact_numbers if n)}"
            )

    for fix in fixes:
        cited = fix.get("fact_ids") or []
        if not cited:
            errors.append(f"{fix.get('id')}: no action without evidence; cite at least one fact id")
            continue
        for fact_id in cited:
            if not FACT_ID.match(str(fact_id)):
                errors.append(f"{fix.get('id')}: {fact_id!r} is not a numbered fact id")
            elif fact_id not in fact_ids:
                errors.append(f"{fix.get('id')}: cites unknown fact id {fact_id}")

    errors.extend(_order_errors(fixes))

    return CheckResult(
        "evidence-check",
        not errors,
        errors,
        details={"fix_count": len(fixes), "fact_count": len(facts)},
    )


def _order_errors(fixes: list[dict[str, Any]]) -> list[str]:
    """Third-party fixes ranked at or above an owned fix from the same run."""
    ranked = [fix for fix in fixes if isinstance(fix.get("rank"), int)]
    last_owned: dict[Any, int] = {}
    for fix in ranked:
        if fix.get("type") not in THIRD_PARTY_TYPES:
            last_owned[fix.get("run_id")] = max(fix["rank"], last_owned.get(fix.get("run_id"), 0))
    return [
        f"{fix.get('id')}: {fix['type']} depends on a third party; rank it after every owned fix"
        for fix in ranked
        if fix.get("type") in THIRD_PARTY_TYPES and fix["rank"] <= last_owned.get(fix.get("run_id"), 0)
    ]
