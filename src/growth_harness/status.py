"""Where each client stands, worked out from its committed files.

Nothing here is recorded by hand, so a stage cannot go stale. Reading never changes a folder.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from growth_harness.client import ClientFolder
from growth_harness.schema import load_json
from growth_harness.validators.score_tally import tally_scores

# Two runs of one baseline are needed before noise can be told from movement.
BASELINE_RUNS = 2


def client_status(root: str | Path) -> dict[str, Any]:
    """One client's stage, next step and latest numbers. A broken folder is reported, not raised."""
    name = Path(root).resolve().name
    try:
        return _status(ClientFolder(root), name)
    except Exception as exc:  # noqa: BLE001 - one broken client must not hide the others
        return {"client": name, "stage": "blocked", "next": f"fix the folder: {exc}"}


def _status(folder: ClientFolder, name: str) -> dict[str, Any]:
    if not folder.root.is_dir():
        raise ValueError("folder not found")
    if folder.brand_path.exists():
        name = load_json(folder.brand_path).get("name", name)
    history = folder.baselines()
    status: dict[str, Any] = {"client": name, "baseline": history[-1]["number"] if history else None}

    def at(stage: str, step: str) -> dict[str, Any]:
        return {**status, "stage": stage, "next": step}

    missing = [p.name for p in (folder.brand_path, folder.config_path, folder.prompt_set_path) if not p.exists()]
    if missing:
        return at("blocked" if history else "setup", f"add {', '.join(missing)}")
    problems = folder.check()
    if problems:
        return at("blocked" if history else "setup", f"fix {'; '.join(problems)}")
    if not history:
        if not load_json(folder.prompt_set_path)["frozen"]:
            return at("setup", "get the owner's yes on the draft questions, then freeze them")
        return at("setup", "lock the baseline")

    tables = load_json(folder.record_path)["tables"] if folder.record_path.exists() else {}
    status["spent_usd"] = round(sum(float(t.get("cost_usd") or 0) for t in tables.get("traces", [])), 2)
    runs = [run for run in tables.get("runs", []) if run.get("baseline") == status["baseline"]]
    completed = sorted((r for r in runs if r["status"] == "completed"), key=lambda r: r["finished_at"])
    status["completed_runs"] = len(completed)
    if completed:
        status["latest"] = _numbers(tables, completed[-1])

    changed = folder.baseline_problem()
    if changed:
        return at("blocked", f"{changed}: undo it, or start a new baseline")
    unfinished = [run["id"] for run in runs if run["status"] in {"pending", "running", "paused"}]
    if unfinished:
        return at("collecting", f"finish run {', '.join(unfinished)}")
    if len(completed) < BASELINE_RUNS:
        return at("baseline", f"do baseline run {len(completed) + 1} of {BASELINE_RUNS}")

    last = completed[-1]["finished_at"]
    shipped = tables.get("shipped_log", [])
    if any(entry["shipped_at"] > last for entry in shipped):
        return at("rerun", "rerun the questions to see whether the shipped fixes moved anything")
    approvals = tables.get("approvals", [])
    waiting = sum(item["status"] == "pending_approval" for item in approvals)
    if waiting:
        return at("fixing", f"{waiting} draft(s) wait for the owner's approval")
    done = {entry["approval_id"] for entry in shipped}
    to_ship = sum(
        item["status"] == "approved" and item["kind"] == "page_change" and item["id"] not in done for item in approvals
    )
    if to_ship:
        return at("fixing", f"{to_ship} approved page change(s) to ship")
    return at("diagnosing", "find why answers miss the brand and draft fixes")


def _numbers(tables: dict[str, Any], run: dict[str, Any]) -> dict[str, Any]:
    asked = (run["prompt_set_id"], run["prompt_set_version"])
    questions = next(p["prompts"] for p in tables["prompt_sets"] if (p["id"], p["version"]) == asked)
    tally = tally_scores(
        [answer for answer in tables["answers"] if answer["run_id"] == run["id"]],
        [score for score in tables["scores"] if score["run_id"] == run["id"]],
        questions,
    ).details
    return {
        "run": run["id"],
        "finished": run["finished_at"][:10],
        "named": tally["mention"]["label"],
        "linked": tally["citation"]["label"],
        "failed_answers": tally["excluded_failures"],
        "by_assistant": [
            {
                "assistant": name,
                "mention": "0 of 0",
                "citation": "0 of 0",
                **{label: rate["label"] for label, rate in tally["by_series"].get(name, {}).items()},
            }
            for name in (f"{engine['engine']}:{engine['surface']}" for engine in run["engines"])
        ],
    }


def format_status(rows: list[dict[str, Any]]) -> str:
    """A plain-text summary. Name mentions and cited links stay separate."""
    blocks = []
    for row in rows:
        lines = [f"{row['client']}: {row['stage']}", f"  Next: {row['next']}"]
        if row.get("baseline"):
            lines.append(
                f"  Baseline {row['baseline']}, {row.get('completed_runs', 0)} completed run(s), "
                f"${row.get('spent_usd', 0):.2f} spent"
            )
        latest = row.get("latest")
        if latest:
            lines.append(
                f"  Latest run {latest['run']} ({latest['finished']}): named in {latest['named']} answers, "
                f"linked in {latest['linked']}, {latest['failed_answers']} failed to collect"
            )
            for part in latest["by_assistant"]:
                shown = f"overview shown for {part['shown']} questions, " if "shown" in part else ""
                lines.append(
                    f"    {part['assistant']}: {shown}named in {part['mention']} answers, linked in {part['citation']}"
                )
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
