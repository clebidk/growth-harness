"""Approval queue for fix lists, outreach drafts, and page changes.

Approving an item records the decision. It never sends, posts, publishes, or merges.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from growth_harness.store import Store

KINDS = {"weekly_fix_list", "outreach_draft", "page_change"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def enqueue(
    store: Store,
    *,
    kind: str,
    payload: dict[str, Any],
    business_id: str | None = None,
    run_id: str | None = None,
    previous_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if kind not in KINDS:
        raise ValueError(f"unknown approval kind: {kind}")
    if kind == "page_change" and not previous_snapshot:
        raise ValueError("page_change requires a previous-version snapshot for rollback")
    item = {
        "id": f"appr-{uuid.uuid4().hex[:10]}",
        "kind": kind,
        "status": "pending_approval",
        "business_id": business_id,
        "run_id": run_id,
        "payload": payload,
        "previous_snapshot": previous_snapshot,
        "created_at": _now(),
        "decided_at": None,
        "decided_by": None,
        "notes": "Draft only. Approval does not send or publish.",
    }
    store.put_approval(item)
    return item


def decide(
    store: Store,
    approval_id: str,
    *,
    approve: bool,
    decided_by: str,
    notes: str | None = None,
) -> dict[str, Any]:
    item = store.get_approval(approval_id)
    if item is None:
        raise KeyError(approval_id)
    if item["status"] not in {"draft", "pending_approval"}:
        raise ValueError(f"{approval_id} is already {item['status']}")
    item["status"] = "approved" if approve else "rejected"
    item["decided_at"] = _now()
    item["decided_by"] = decided_by
    if notes:
        item["notes"] = notes
    store.put_approval(item)
    return item


def rollback_page_change(store: Store, approval_id: str) -> dict[str, Any]:
    item = store.get_approval(approval_id)
    if item is None:
        raise KeyError(approval_id)
    if item["kind"] != "page_change":
        raise ValueError("rollback applies to page_change items only")
    snapshot = item.get("previous_snapshot")
    if not snapshot:
        raise ValueError("no previous snapshot stored")
    draft = enqueue(
        store,
        kind="page_change",
        payload={
            "page": snapshot.get("page"),
            "restored_from": approval_id,
            "content": snapshot.get("content"),
            "publish": False,
        },
        business_id=item.get("business_id"),
        run_id=item.get("run_id"),
        previous_snapshot=snapshot,
    )
    item["status"] = "rolled_back"
    item["notes"] = f"Rollback draft {draft['id']} created. Nothing published."
    store.put_approval(item)
    return draft


def record_shipped(
    store: Store,
    *,
    fix_id: str,
    approval_id: str,
    fact_ids: list[str],
    answer_ids: list[str],
    notes: str | None = None,
) -> dict[str, Any]:
    approval = store.get_approval(approval_id)
    if approval is None:
        raise KeyError(approval_id)
    if approval["status"] != "approved":
        raise ValueError("shipped log requires an approved item; the harness never auto-ships")
    entry = {
        "id": f"ship-{uuid.uuid4().hex[:10]}",
        "fix_id": fix_id,
        "approval_id": approval_id,
        "shipped_at": _now(),
        "notes": notes or "Recorded after the owner shipped the approved change.",
        "fact_ids": fact_ids,
        "answer_ids": answer_ids,
    }
    store.put_shipped(entry)
    return entry
