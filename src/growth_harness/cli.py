"""Command-line interface for validators, evals, store, runner, and approvals."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from growth_harness.approvals.attribution import attribute
from growth_harness.approvals.queue import (
    decide,
    diff_page_change,
    enqueue,
    export_outreach,
    record_shipped,
    rollback_page_change,
)
from growth_harness.contracts import check_contracts
from growth_harness.evals.calibration import calibrate
from growth_harness.evals.runner import run_golden_evals
from growth_harness.observability.trace import audit_trail
from growth_harness.paths import fixtures_dir, repo_root
from growth_harness.runner.adapters import ImportCollector
from growth_harness.runner.collectors import FixtureCollector
from growth_harness.runner.search_console import import_search_console
from growth_harness.runner.site_checks import check_directory, check_site, http_fetch
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.schema import SCHEMA_FILES, check_all_schemas, load_json, validate_instance
from growth_harness.scoring.baseline import score_answer
from growth_harness.scoring.claude_client import ClaudeJudgeClient
from growth_harness.scoring.llm_judge import LLMJudgeScorer
from growth_harness.store import Store
from growth_harness.validators.evidence_check import check_evidence
from growth_harness.validators.failure_classify import classify_answer, classify_record
from growth_harness.validators.noise_floor import compute_noise_floor
from growth_harness.validators.prompt_lint import lint_prompt_set
from growth_harness.validators.score_tally import tally_scores


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="growth-harness")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("schema-check", help="Validate JSON Schemas and synthetic fixtures")
    sub.add_parser("contracts-check", help="Validate machine-readable stage contracts")

    lint = sub.add_parser("prompt-lint", help="Lint a prompt set")
    lint.add_argument("prompt_set")
    lint.add_argument("--brand", required=True)
    lint.add_argument("--previous")

    fail = sub.add_parser("failure-classify", help="Classify an answer as real or failed")
    fail.add_argument("--text")
    fail.add_argument("--file")
    fail.add_argument("--error")

    evidence = sub.add_parser("evidence-check", help="Check that every fix cites a fact")
    evidence.add_argument("--fixes", required=True)
    evidence.add_argument("--facts", required=True)

    tally = sub.add_parser("score-tally", help="Tally mention, recommendation, and citation")
    tally.add_argument("--store", required=True)
    tally.add_argument("--run", required=True)
    tally.add_argument("--prompt-set", required=True)

    noise = sub.add_parser("noise-floor", help="Compute baseline noise floor")
    noise.add_argument("--baseline-a", required=True, help="JSON tally details")
    noise.add_argument("--baseline-b", required=True)
    noise.add_argument("--current")
    noise.add_argument("--previous")

    score = sub.add_parser("score", help="Score one answer with the baseline scorer")
    score.add_argument("--answer", required=True)
    score.add_argument("--brand", required=True)
    score.add_argument("--prompt")

    evals = sub.add_parser("evals", help="Replay the golden eval set")
    evals.add_argument("--min-agreement", type=float, default=0.9)
    evals.add_argument("--min-kappa", type=float, default=0.8)

    store_p = sub.add_parser("store", help="SQLite store commands")
    store_sub = store_p.add_subparsers(dest="store_command", required=True)
    init_p = store_sub.add_parser("init")
    init_p.add_argument("--db", required=True)
    export_p = store_sub.add_parser("export")
    export_p.add_argument("--db", required=True)
    export_p.add_argument("--out", required=True)
    import_p = store_sub.add_parser("import")
    import_p.add_argument("--db", required=True)
    import_p.add_argument("--in", dest="infile", required=True)

    weekly = sub.add_parser("weekly", help="Run or resume the weekly loop with the fixture collector")
    weekly.add_argument("--db", required=True)
    weekly.add_argument("--config", required=True)
    weekly.add_argument("--brand", required=True)
    weekly.add_argument("--prompt-set", required=True)
    weekly.add_argument("--run-id")
    weekly.add_argument("--resume")
    weekly.add_argument("--answers", help="Replay recorded answers from a JSON file instead of the fixture")

    calibration = sub.add_parser("calibrate", help="Score the expanded labelled set and list disagreements")
    calibration.add_argument("--scorer", choices=["baseline", "llm"], default="baseline")
    calibration.add_argument(
        "--max-cost-usd", type=float, default=0.0, help="Spending cap for --scorer llm; 0 blocks every call"
    )

    site = sub.add_parser("site-check", help="Check robots.txt, llms.txt, metadata and template leaks")
    site_source = site.add_mutually_exclusive_group(required=True)
    site_source.add_argument("--dir", help="Folder of saved files (offline)")
    site_source.add_argument("--url", help="Live site; needs --allow-network")
    site.add_argument("--page", action="append", help="Page path to check with --url; repeatable")
    site.add_argument("--allow-network", action="store_true")

    gsc = sub.add_parser("gsc-import", help="Summarize a Search Console CSV export")
    gsc.add_argument("--csv", required=True)
    gsc.add_argument("--brand")

    approve = sub.add_parser("approve", help="Draft-only approval queue")
    approve_sub = approve.add_subparsers(dest="approve_command", required=True)
    list_p = approve_sub.add_parser("list")
    list_p.add_argument("--db", required=True)
    list_p.add_argument("--status")
    enq = approve_sub.add_parser("enqueue")
    enq.add_argument("--db", required=True)
    enq.add_argument("--kind", required=True)
    enq.add_argument("--payload", required=True)
    enq.add_argument("--snapshot")
    enq.add_argument("--business-id")
    enq.add_argument("--run-id")
    dec = approve_sub.add_parser("decide")
    dec.add_argument("--db", required=True)
    dec.add_argument("--id", required=True)
    dec.add_argument("--approve", action="store_true")
    dec.add_argument("--reject", action="store_true")
    dec.add_argument("--by", required=True)
    rb = approve_sub.add_parser("rollback")
    rb.add_argument("--db", required=True)
    rb.add_argument("--id", required=True)
    for name, text in (
        ("diff", "Show a page change as a unified diff"),
        ("export-outreach", "Print an approved outreach draft for a person to send"),
    ):
        command = approve_sub.add_parser(name, help=text)
        command.add_argument("--db", required=True)
        command.add_argument("--id", required=True)
    shipped = approve_sub.add_parser("shipped", help="Record that the owner shipped an approved fix")
    shipped.add_argument("--db", required=True)
    shipped.add_argument("--id", required=True)
    shipped.add_argument("--fix-id", required=True)
    shipped.add_argument("--fact-ids", nargs="*", default=[])
    shipped.add_argument("--answer-ids", nargs="*", default=[])

    attribution = sub.add_parser("attribute", help="Compare shipped fixes' target answers between two runs")
    attribution.add_argument("--db", required=True)
    attribution.add_argument("--before", required=True)
    attribution.add_argument("--after", required=True)

    audit = sub.add_parser("audit-trail", help="Link fixes to fact ids and answer ids")
    audit.add_argument("--db", required=True)
    audit.add_argument("--run", required=True)

    args = parser.parse_args(argv)
    try:
        return _dispatch(args)
    except Exception as exc:  # noqa: BLE001 - CLI converts errors to exit codes
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "schema-check":
        return _schema_check()
    if args.command == "contracts-check":
        result = check_contracts()
        _print(result.to_dict())
        return 0 if result.ok else 1
    if args.command == "prompt-lint":
        previous = load_json(Path(args.previous)) if args.previous else None
        result = lint_prompt_set(load_json(Path(args.prompt_set)), load_json(Path(args.brand)), previous)
        _print(result.to_dict())
        return 0 if result.ok else 1
    if args.command == "failure-classify":
        text = args.text
        record = None
        if args.file:
            record = load_json(Path(args.file))
            text = record.get("raw_text")
        result = classify_record(record) if record else classify_answer(text, collector_error=args.error)
        _print(result)
        return 0
    if args.command == "evidence-check":
        result = check_evidence(load_json(Path(args.fixes)), load_json(Path(args.facts)))
        _print(result.to_dict())
        return 0 if result.ok else 1
    if args.command == "score-tally":
        store = Store(args.store)
        prompt_set = load_json(Path(args.prompt_set))
        result = tally_scores(store.list_answers(args.run), store.list_scores(args.run), prompt_set["prompts"])
        _print(result.to_dict())
        store.close()
        return 0 if result.ok else 1
    if args.command == "noise-floor":
        current = load_json(Path(args.current)) if args.current else None
        previous = load_json(Path(args.previous)) if args.previous else None
        result = compute_noise_floor(
            load_json(Path(args.baseline_a)),
            load_json(Path(args.baseline_b)),
            current,
            previous,
        )
        _print(result.to_dict())
        return 0 if result.ok else 1
    if args.command == "score":
        prompt = load_json(Path(args.prompt)) if args.prompt else None
        _print(score_answer(load_json(Path(args.answer)), load_json(Path(args.brand)), prompt))
        return 0
    if args.command == "evals":
        brand = load_json(fixtures_dir() / "synthetic" / "cedar-and-steam" / "brand.json")
        prompt_set = load_json(fixtures_dir() / "synthetic" / "cedar-and-steam" / "prompt_set.v1.json")
        report = run_golden_evals(
            brand,
            prompt_set,
            min_agreement=args.min_agreement,
            min_kappa=args.min_kappa,
        )
        _print({k: v for k, v in report.items() if k != "rows"} | {"mismatches": [r for r in report["rows"] if not r["match"]]})
        return 0 if report["ok"] else 1
    if args.command == "calibrate":
        return _calibrate(args)
    if args.command == "site-check":
        return _site_check(args)
    if args.command == "gsc-import":
        brand = load_json(Path(args.brand)) if args.brand else None
        _print(import_search_console(Path(args.csv), brand))
        return 0
    if args.command == "store":
        return _store_cmd(args)
    if args.command == "weekly":
        return _weekly(args)
    if args.command == "approve":
        return _approve(args)
    if args.command == "attribute":
        store = Store(args.db)
        _print(attribute(store, args.before, args.after))
        store.close()
        return 0
    if args.command == "audit-trail":
        store = Store(args.db)
        _print(audit_trail(store, args.run))
        store.close()
        return 0
    return 2


def _schema_check() -> int:
    problems = check_all_schemas()
    fixture_root = fixtures_dir() / "synthetic" / "cedar-and-steam"
    mapping = {
        "brand": fixture_root / "brand.json",
        "prompt_set": fixture_root / "prompt_set.v1.json",
        "business_config": fixture_root / "business_config.json",
    }
    for name, path in mapping.items():
        problems.extend(f"{path.name}: {msg}" for msg in validate_instance(name, load_json(path)))
    facts = load_json(fixture_root / "facts.json")
    for fact in facts:
        problems.extend(f"facts: {msg}" for msg in validate_instance("fact", fact))
    fixes = load_json(fixture_root / "fixes.json")
    for fix in fixes:
        problems.extend(f"fixes: {msg}" for msg in validate_instance("fix", fix))
    if problems:
        _print({"ok": False, "problems": problems, "schemas": list(SCHEMA_FILES)})
        return 1
    _print({"ok": True, "schemas": list(SCHEMA_FILES), "root": str(repo_root())})
    return 0


def _store_cmd(args: argparse.Namespace) -> int:
    store = Store(args.db)
    if args.store_command == "init":
        _print({"ok": True, "db": args.db})
    elif args.store_command == "export":
        Path(args.out).write_text(json.dumps(store.export_json(), indent=2), encoding="utf-8")
        _print({"ok": True, "out": args.out})
    elif args.store_command == "import":
        store.import_json(load_json(Path(args.infile)))
        _print({"ok": True, "db": args.db})
    store.close()
    return 0


def _fixture(name: str) -> Any:
    return load_json(fixtures_dir() / "synthetic" / "cedar-and-steam" / name)


def _calibrate(args: argparse.Namespace) -> int:
    client = None
    scorer = score_answer
    if args.scorer == "llm":
        client = ClaudeJudgeClient(max_cost_usd=args.max_cost_usd)
        scorer = LLMJudgeScorer(client).score_answer
    report = calibrate(scorer, _fixture("brand.json"), _fixture("prompt_set.v1.json"))
    if client:
        report["judge"] = {"model": client.model, "calls": client.calls, "spent_usd": round(client.spent_usd, 4)}
    _print(report)
    return 1 if report["errors"] else 0


def _site_check(args: argparse.Namespace) -> int:
    if args.dir:
        _print(check_directory(Path(args.dir)))
        return 0
    if not args.allow_network:
        raise SystemExit("--url fetches a live site; pass --allow-network to do that")
    _print(check_site(args.url, http_fetch, tuple(args.page or ["/"])))
    return 0


def _weekly(args: argparse.Namespace) -> int:
    store = Store(args.db)
    runner = WeeklyRunner(
        store,
        ImportCollector.from_file(Path(args.answers)) if args.answers else FixtureCollector(),
        brand=load_json(Path(args.brand)),
        prompt_set=load_json(Path(args.prompt_set)),
        config=load_json(Path(args.config)),
    )
    if args.resume:
        run = runner.resume(args.resume)
    else:
        started = runner.start_run(args.run_id)
        run = runner.execute(started["id"])
    _print(
        {
            "run": run,
            "answers": len(store.list_answers(run["id"])),
            "dead_letters": store.list_dead_letters(run["id"]),
            "traces": store.list_traces(run["id"]),
        }
    )
    store.close()
    return 0 if run["status"] == "completed" else 1


def _approve(args: argparse.Namespace) -> int:
    store = Store(args.db)
    if args.approve_command == "list":
        _print(store.list_approvals(args.status))
    elif args.approve_command == "enqueue":
        snapshot = load_json(Path(args.snapshot)) if args.snapshot else None
        item = enqueue(
            store,
            kind=args.kind,
            payload=load_json(Path(args.payload)),
            business_id=args.business_id,
            run_id=args.run_id,
            previous_snapshot=snapshot,
        )
        _print(item)
    elif args.approve_command == "decide":
        if args.approve == args.reject:
            raise ValueError("pass exactly one of --approve or --reject")
        _print(decide(store, args.id, approve=args.approve, decided_by=args.by))
    elif args.approve_command == "rollback":
        _print(rollback_page_change(store, args.id))
    elif args.approve_command == "diff":
        print(diff_page_change(store, args.id))
    elif args.approve_command == "export-outreach":
        print(export_outreach(store, args.id))
    elif args.approve_command == "shipped":
        _print(
            record_shipped(
                store,
                fix_id=args.fix_id,
                approval_id=args.id,
                fact_ids=args.fact_ids,
                answer_ids=args.answer_ids,
            )
        )
    store.close()
    return 0


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2, default=str))


if __name__ == "__main__":
    raise SystemExit(main())
