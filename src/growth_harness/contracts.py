"""Load and check machine-readable stage contracts."""

from __future__ import annotations

from growth_harness.paths import contracts_dir
from growth_harness.schema import load_json
from growth_harness.validators.result import CheckResult

REQUIRED_STAGES = ["discover", "ask", "score", "diagnose", "fix", "rerun"]
REQUIRED_SEARCH = ["gsc_baseline", "map_pages", "page_change", "page_measure"]
REQUIRED_FIELDS = [
    "id",
    "workflow",
    "name",
    "inputs",
    "outputs",
    "pass_checks",
    "fail_checks",
    "retry",
    "human_approval_gates",
]


def check_contracts() -> CheckResult:
    errors: list[str] = []
    stages_doc = load_json(contracts_dir() / "stages.json")
    catalog = load_json(contracts_dir() / "engine-catalog.json")
    stages = {stage["id"]: stage for stage in stages_doc.get("stages", [])}
    for stage_id in REQUIRED_STAGES + REQUIRED_SEARCH:
        stage = stages.get(stage_id)
        if not stage:
            errors.append(f"missing stage contract: {stage_id}")
            continue
        for field in REQUIRED_FIELDS:
            if not stage.get(field):
                errors.append(f"{stage_id}: missing {field}")
        retry = stage.get("retry") or {}
        if "semantics" not in retry:
            errors.append(f"{stage_id}: retry.semantics missing")
    engine_ids = {engine["id"] for engine in catalog.get("engines", [])}
    for needed in ["chatgpt", "perplexity", "gemini", "claude", "copilot", "grok", "google"]:
        if needed not in engine_ids:
            errors.append(f"engine catalog missing {needed}")
    return CheckResult(
        "contracts-check",
        not errors,
        errors,
        details={"stage_count": len(stages), "engine_count": len(engine_ids)},
    )
