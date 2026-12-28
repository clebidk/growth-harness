"""Approval queue for fix lists, outreach drafts, and page changes.

Approving an item records the decision. It never sends, posts, publishes, or merges.
"""

from __future__ import annotations

import difflib
import uuid
from datetime import datetime, timezone
from typing import Any

from growth_harness.store import Store

KINDS = {"weekly_fix_list", "outreach_draft", "page_change"}


OUTREACH_FIELDS = ("to", "subject", "body")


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
    if kind == "outreach_draft":
        missing = [field for field in OUTREACH_FIELDS if not payload.get(field)]
        if missing:
            raise ValueError(f"outreach_draft is missing: {', '.join(missing)}")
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


def _new_content(item: dict[str, Any]) -> str | None:
    payload = item["payload"]
    return payload.get("content", payload.get("after"))


def diff_page_change(store: Store, approval_id: str) -> str:
    """Unified diff from the stored snapshot to the proposed content."""
    item = store.get_approval(approval_id)
    if item is None:
        raise KeyError(approval_id)
    if item["kind"] != "page_change":
        raise ValueError("diff applies to page_change items only")
    before, after = item["previous_snapshot"].get("content"), _new_content(item)
    if before is None or after is None:
        raise ValueError("diff needs content in both the snapshot and the payload")
    page = item["payload"].get("page", "page")
    return "\n".join(
        difflib.unified_diff(
            before.splitlines(), after.splitlines(), f"before {page}", f"after {page}", lineterm=""
        )
    )


def export_outreach(store: Store, approval_id: str) -> str:
    """Text of an approved draft, for a person to send. The harness has no send path."""
    item = store.get_approval(approval_id)
    if item is None:
        raise KeyError(approval_id)
    if item["kind"] != "outreach_draft":
        raise ValueError("export applies to outreach_draft items only")
    if item["status"] != "approved":
        raise ValueError(f"{approval_id} is {item['status']}; only approved drafts can be exported")
    payload = item["payload"]
    return f"DRAFT - NOT SENT\nTo: {payload['to']}\nSubject: {payload['subject']}\n\n{payload['body']}\n"


def rollback_page_change(store: Store, approval_id: str) -> dict[str, Any]:
    item = store.get_approval(approval_id)
    if item is None:
        raise KeyError(approval_id)
    if item["kind"] != "page_change":
        raise ValueError("rollback applies to page_change items only")
    if item["status"] != "approved":
        raise ValueError(f"{approval_id} is {item['status']}; only an approved change can be rolled back")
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
        previous_snapshot={"page": snapshot.get("page"), "content": _new_content(item)},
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
