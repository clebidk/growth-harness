"""Per-stage traces and fix-to-evidence audit trails."""

from __future__ import annotations

import time
import uuid
from typing import Any

from growth_harness.store import Store


def start_trace(store: Store, run_id: str, stage: str) -> dict[str, Any]:
    trace = {
        "id": f"tr-{uuid.uuid4().hex[:12]}",
        "run_id": run_id,
        "stage": stage,
        "started_at": time.time(),
        "ended_at": None,
        "duration_ms": None,
        "tokens": 0,
        "cost_usd": 0.0,
        "events": [],
    }
    store.put_trace(trace)
    return trace


def add_cost(trace: dict[str, Any], *, tokens: int = 0, cost_usd: float = 0.0, event: str | None = None) -> None:
    trace["tokens"] = int(trace.get("tokens") or 0) + tokens
    trace["cost_usd"] = float(trace.get("cost_usd") or 0.0) + cost_usd
    if event:
        trace.setdefault("events", []).append(event)


def finish_trace(store: Store, trace: dict[str, Any]) -> dict[str, Any]:
    ended = time.time()
    trace["ended_at"] = ended
    trace["duration_ms"] = int((ended - float(trace["started_at"])) * 1000)
    store.put_trace(trace)
    return trace


def audit_trail(store: Store, run_id: str) -> list[dict[str, Any]]:
    facts = {fact["id"]: fact for fact in store.list_facts(run_id)}
    trail = []
    for fix in store.list_fixes(run_id):
        fact_ids = list(fix.get("fact_ids") or [])
        answer_ids: list[str] = list(fix.get("answer_ids") or [])
        for fact_id in fact_ids:
            fact = facts.get(fact_id)
            if fact:
                for answer_id in fact.get("answer_ids") or []:
                    if answer_id not in answer_ids:
                        answer_ids.append(answer_id)
        trail.append(
            {
                "fix_id": fix["id"],
                "fact_ids": fact_ids,
                "answer_ids": answer_ids,
                "action": fix.get("action"),
            }
        )
    return trail


def budget_exceeded(config: dict[str, Any], traces: list[dict[str, Any]]) -> str | None:
    budgets = config["budgets"]
    tokens = sum(int(trace.get("tokens") or 0) for trace in traces)
    cost = sum(float(trace.get("cost_usd") or 0.0) for trace in traces)
    if tokens > budgets["max_tokens"]:
        return f"token budget exceeded: {tokens} > {budgets['max_tokens']}"
    if cost > budgets["max_cost_usd"]:
        return f"cost budget exceeded: {cost} > {budgets['max_cost_usd']}"
    return None
