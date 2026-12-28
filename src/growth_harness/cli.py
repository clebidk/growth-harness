"""Command-line interface for validators, evals, store, runner, and approvals."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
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
from growth_harness.client import ClientFolder
from growth_harness.contracts import check_contracts
from growth_harness.evals.calibration import calibrate
from growth_harness.evals.runner import run_golden_evals
from growth_harness.observability.trace import audit_trail
from growth_harness.paths import fixtures_dir, repo_root
from growth_harness.runner.adapters import ImportCollector
from growth_harness.runner.collectors import FixtureCollector
from growth_harness.runner.live import ENGINES, build_collector, plan, problems, series, with_models
from growth_harness.runner.search_console import import_search_console
from growth_harness.runner.site_checks import check_directory, check_site, http_fetch
from growth_harness.runner.weekly import WeeklyRunner
from growth_harness.runner.answer_files import save_answers
from growth_harness.runner.worksheet import build_worksheet, load_answers, missing_answers
from growth_harness.schema import SCHEMA_FILES, check_all_schemas, load_json, validate_instance
from growth_harness.scoring.baseline import score_answer
from growth_harness.scoring.claude_client import ClaudeJudgeClient
from growth_harness.scoring.llm_judge import LLMJudgeScorer
from growth_harness.status import client_status, format_status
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
    _database_argument(tally, "--store")
    tally.add_argument("--run", required=True)
    tally.add_argument("--prompt-set", help="Required unless --client is given")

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

    weekly = sub.add_parser("weekly", help="Run or resume the weekly loop; uses synthetic answers unless told otherwise")
    _database_argument(weekly)
    weekly.add_argument("--config", help="Required unless --client is given")
    weekly.add_argument("--brand", help="Required unless --client is given")
    weekly.add_argument("--prompt-set", help="Required unless --client is given")
    weekly.add_argument("--run-id")
    weekly.add_argument("--resume")
    weekly.add_argument("--answers", help="Use recorded answers from a filled answer sheet or a folder of .md answers")
    weekly.add_argument("--live", action="store_true", help="Ask the assistants that are not in --answers. Can cost money")
    weekly.add_argument("--max-cost-usd", type=float, help="Most this run may spend in total. Required with --live")

    sheet = sub.add_parser("worksheet", help="Make a page for copying answers from the real apps by hand. Free")
    sheet.add_argument("folder", help="Client folder")
    sheet.add_argument("--engines", nargs="+", help="Default: the apps that cannot be collected automatically")
    sheet.add_argument("--label", default=date.today().isoformat(), help="Name of this round; default is today's date")
    sheet.add_argument("--out", help="Default: data/worksheet-LABEL.html in the client folder")

    files = sub.add_parser("save-answers", help="Save a filled answer sheet as one .md file per answer. Free")
    files.add_argument("folder", help="Client folder")
    files.add_argument("answers", help="The file downloaded from the answer sheet")
    files.add_argument("--label", help="Name of this round; default is the sheet's own label")

    live = sub.add_parser("live-check", help="Show what a live run would ask and cost, and what is missing. Free")
    live.add_argument("folder", help="Client folder")
    live.add_argument("--ask", help="Ask every assistant this one question and print the answers. API calls are paid. Saves nothing")

    client = sub.add_parser("client", help="Set up or check one client's private folder")
    client_sub = client.add_subparsers(dest="client_command", required=True)
    client_init = client_sub.add_parser("init", help="Create a client folder from checked files")
    client_init.add_argument("folder")
    client_init.add_argument("--brand", required=True)
    client_init.add_argument("--config", required=True)
    client_init.add_argument("--prompt-set", help="Can be added later as prompt_set.json")
    client_check = client_sub.add_parser("check", help="Check that a client folder's files belong together")
    client_check.add_argument("folder")
    client_status_p = client_sub.add_parser("status", help="Show the stage and next step of one or more clients")
    client_status_p.add_argument("folders", nargs="+")
    client_status_p.add_argument("--json", action="store_true")
    client_lock = client_sub.add_parser("lock", help="Lock the questions, scoring and assistants a baseline measures")
    client_lock.add_argument("folder")
    client_lock.add_argument("--new-baseline", action="store_true", help="Needed when something locked has changed")
    client_lock.add_argument("--reason", help="Why a new baseline starts")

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
    _database_argument(list_p)
    list_p.add_argument("--status")
    enq = approve_sub.add_parser("enqueue")
    _database_argument(enq)
    enq.add_argument("--kind", required=True)
    enq.add_argument("--payload", required=True)
    enq.add_argument("--snapshot")
    enq.add_argument("--business-id")
    enq.add_argument("--run-id")
    dec = approve_sub.add_parser("decide")
    _database_argument(dec)
    dec.add_argument("--id", required=True)
    dec.add_argument("--approve", action="store_true")
    dec.add_argument("--reject", action="store_true")
    dec.add_argument("--by", required=True)
    rb = approve_sub.add_parser("rollback")
    _database_argument(rb)
    rb.add_argument("--id", required=True)
    for name, text in (
        ("diff", "Show a page change as a unified diff"),
        ("export-outreach", "Print an approved outreach draft for a person to send"),
    ):
        command = approve_sub.add_parser(name, help=text)
        _database_argument(command)
        command.add_argument("--id", required=True)
    shipped = approve_sub.add_parser("shipped", help="Record that the owner shipped an approved fix")
    _database_argument(shipped)
    shipped.add_argument("--id", required=True)
    shipped.add_argument("--fix-id", required=True)
    shipped.add_argument("--fact-ids", nargs="*", default=[])
    shipped.add_argument("--answer-ids", nargs="*", default=[])

    attribution = sub.add_parser("attribute", help="Compare shipped fixes' target answers between two runs")
    _database_argument(attribution)
    attribution.add_argument("--before", required=True)
    attribution.add_argument("--after", required=True)

    audit = sub.add_parser("audit-trail", help="Link fixes to fact ids and answer ids")
    _database_argument(audit)
    audit.add_argument("--run", required=True)

    args = parser.parse_args(argv)
    try:
        if getattr(args, "client", None):
            return _with_client(args)
        return _dispatch(args)
    except Exception as exc:  # noqa: BLE001 - CLI converts errors to exit codes
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _database_argument(parser: argparse.ArgumentParser, flag: str = "--db") -> None:
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(flag)
    group.add_argument("--client", help="Client folder: use its files and database, then save its record")


def _with_client(args: argparse.Namespace) -> int:
    folder = ClientFolder(args.client)
    database = str(folder.open())
    if args.command == "weekly" and not (args.answers or args.live):
        raise ValueError("a client run needs --live or --answers; the synthetic fixture must not enter a client's record")
    if args.command in {"weekly", "score-tally"}:
        given = [name for name in ("brand", "config", "prompt_set") if getattr(args, name, None)]
        if given:
            raise ValueError(f"--client already supplies: {', '.join(given)}")
        if not folder.prompt_set_path.exists():
            raise ValueError(f"{folder.root} has no prompt_set.json yet")
        args.brand, args.config = str(folder.brand_path), str(folder.config_path)
        args.prompt_set = str(folder.prompt_set_path)
    if args.command == "weekly":
        problem = folder.baseline_problem()
        if problem:
            raise ValueError(problem)
        args.baseline = folder.baselines()[-1]["number"]
    if args.command == "score-tally":
        args.store = database
    else:
        args.db = database
    if args.command == "approve" and args.approve_command == "enqueue" and not args.business_id:
        args.business_id = load_json(folder.config_path)["business_id"]
    try:
        return _dispatch(args)
    finally:
        folder.save()


def _client(args: argparse.Namespace) -> int:
    if args.client_command == "init":
        prompt_set = load_json(Path(args.prompt_set)) if args.prompt_set else None
        folder = ClientFolder.init(args.folder, load_json(Path(args.brand)), load_json(Path(args.config)), prompt_set)
        _print({"ok": True, "folder": str(folder.root), "questions": prompt_set is not None})
        return 0
    if args.client_command == "status":
        rows = [client_status(root) for root in args.folders]
        if args.json:
            _print(rows)
        else:
            print(format_status(rows))
        return 0
    folder = ClientFolder(args.folder)
    if args.client_command == "lock":
        _print({"ok": True, "baseline": folder.lock(args.new_baseline, args.reason)})
        return 0
    problems = folder.check()
    history = folder.baselines()
    if history and not problems:
        problem = folder.baseline_problem() if folder.prompt_set_path.exists() else "prompt_set.json is missing"
        problems = [problem] if problem else []
    _print(
        {
            "ok": not problems,
            "problems": problems,
            "questions": folder.prompt_set_path.exists(),
            "baseline": history[-1]["number"] if history else None,
        }
    )
    return 1 if problems else 0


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
        if not args.prompt_set:
            raise ValueError("score-tally needs --prompt-set, or --client")
        store = Store(args.store)
        prompt_set = load_json(Path(args.prompt_set))
        if args.client:
            # An older run is tallied with the questions it asked, not today's.
            run = store.get_run(args.run)
            if run is None:
                raise ValueError(f"no run {args.run} in this client's record")
            prompt_set = store.get_prompt_set(run["prompt_set_id"], run["prompt_set_version"]) or prompt_set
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
    if args.command == "client":
        return _client(args)
    if args.command == "worksheet":
        return _worksheet(args)
    if args.command == "save-answers":
        return _save_answers(args)
    if args.command == "live-check":
        return _live_check(args)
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


def _worksheet(args: argparse.Namespace) -> int:
    folder = ClientFolder(args.folder)
    errors = folder.check()
    if errors:
        raise ValueError("; ".join(errors))
    if not folder.prompt_set_path.exists():
        raise ValueError(f"{folder.root} has no prompt_set.json yet")
    config = load_json(folder.config_path)
    apps = [engine for engine in config["engines"] if engine["surface"] == "consumer_app"]
    names = args.engines or [engine["engine"] for engine in apps if series(engine) not in ENGINES]
    not_apps = [name for name in names if name not in {engine["engine"] for engine in apps}]
    if not_apps:
        raise ValueError(f"the settings do not collect these from the app: {', '.join(not_apps)}")
    prompt_set = load_json(folder.prompt_set_path)
    out = Path(args.out) if args.out else folder.root / "data" / f"worksheet-{args.label}.html"
    if out.resolve().is_relative_to(repo_root()):
        raise ValueError("client questions must stay out of the harness repository, which is public")
    page = build_worksheet(load_json(folder.brand_path), config, prompt_set, names, args.label)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    _print({"ok": True, "page": str(out), "engines": names, "answers": len(names) * len(prompt_set["prompts"])})
    return 0


def _save_answers(args: argparse.Namespace) -> int:
    folder = ClientFolder(args.folder)
    errors = folder.check()
    if errors:
        raise ValueError("; ".join(errors))
    config, prompt_set = load_json(folder.config_path), load_json(folder.prompt_set_path)
    source = Path(args.answers)
    records = load_answers(source, config, prompt_set)
    expected = {(series(engine), prompt["id"]) for engine in config["engines"] for prompt in prompt_set["prompts"]}
    unknown = [f"{r['engine']} {r['prompt_id']}" for r in records if (series(r), r["prompt_id"]) not in expected]
    if unknown:
        raise ValueError(f"not in this client's settings and questions: {', '.join(unknown[:10])}")
    content = load_json(source)
    label = args.label or (content.get("label") if isinstance(content, dict) else None)
    if not label or not re.fullmatch(r"[\w-][\w .-]*", label):
        raise ValueError("pass --label with a plain name for this round, such as baseline-1")
    head = {
        "business_id": config["business_id"],
        "prompt_set_id": prompt_set["id"],
        "prompt_set_version": prompt_set["version"],
    }
    out = folder.root / "answers" / label
    saved = save_answers(records, head, out)
    _print({
        "ok": True,
        "folder": str(out),
        "saved": len(saved),
        "missing": missing_answers(records, config["engines"], prompt_set),
    })
    return 0


def _live_check(args: argparse.Namespace) -> int:
    folder = ClientFolder(args.folder)
    errors = folder.check()
    if errors:
        raise ValueError("; ".join(errors))
    config = load_json(folder.config_path)
    questions = load_json(folder.prompt_set_path)["prompts"] if folder.prompt_set_path.exists() else []
    by_hand = [e for e in config["engines"] if e["surface"] == "consumer_app" and series(e) not in ENGINES]
    automatic = [e for e in config["engines"] if e not in by_hand]
    found = problems(automatic, config["locale"], os.environ)
    if not questions:
        found.append("no prompt_set.json yet")
    estimate = plan(automatic, len(questions))
    for limit, needed in (("max_tokens", "estimated_tokens"), ("max_cost_usd", "estimated_usd")):
        if estimate[needed] > config["budgets"][limit]:
            found.append(f"settings limit {limit} {config['budgets'][limit]} is below the estimate of {estimate[needed]}")
    report = {"ready": not found, "problems": found, "copy_by_hand": [e["engine"] for e in by_hand], **estimate}
    if args.ask:
        engines = with_models(automatic)
        collector = build_collector(
            engines, config["locale"], os.environ, timeout_s=config["budgets"]["max_latency_ms_per_answer"] / 1000
        )
        report["asked"] = args.ask
        report["results"] = []
        for engine in engines:
            try:
                result = collector.collect(
                    prompt={"id": "live-check", "text": args.ask},
                    engine=engine["engine"],
                    surface=engine["surface"],
                    location=config["locale"]["location_label"],
                    sample=1,
                )
            except Exception as exc:  # noqa: BLE001 - one broken assistant must not hide the others
                result = {"collection_error": f"{type(exc).__name__}: {exc}"}
            report["results"].append({**engine, **result})
    _print(report)
    failed = any(result.get("collection_error") for result in report.get("results", []))
    return 1 if found or failed else 0


def _weekly(args: argparse.Namespace) -> int:
    if not (args.brand and args.config and args.prompt_set):
        raise ValueError("weekly needs --brand, --config and --prompt-set, or --client")
    config = load_json(Path(args.config))
    if args.live:
        if args.max_cost_usd is None:
            raise ValueError("--live can spend money: pass --max-cost-usd (live-check shows an estimate)")
        if args.max_cost_usd > config["budgets"]["max_cost_usd"]:
            raise ValueError(f"--max-cost-usd is above the {config['budgets']['max_cost_usd']} limit in the settings")
        config["engines"] = with_models(config["engines"])
    elif args.max_cost_usd is not None:
        raise ValueError("--max-cost-usd only applies to --live")
    prompt_set = load_json(Path(args.prompt_set))
    records = load_answers(Path(args.answers), config, prompt_set) if args.answers else []
    recorded = {series(record) for record in records}
    store = Store(args.db)
    if args.answers:
        expected = [engine for engine in config["engines"] if not args.live or series(engine) in recorded]
        missing = missing_answers(records, expected, prompt_set)
        if missing:
            raise ValueError(f"{len(missing)} answers are missing from {args.answers}: {', '.join(missing[:10])}")
    if args.live:
        # A resumed run keeps the assistants and models it started with.
        resumed = store.get_run(args.resume) if args.resume else None
        engines = resumed["engines"] if resumed else config["engines"]
        to_ask = [engine for engine in engines if series(engine) not in recorded]
        if not to_ask:
            raise ValueError("every assistant is already in --answers; leave out --live")
        collector = build_collector(
            to_ask,
            config["locale"],
            os.environ,
            timeout_s=config["budgets"]["max_latency_ms_per_answer"] / 1000,
        )
        collector.providers.update({name: ImportCollector(records).collect for name in recorded})
    else:
        collector = ImportCollector(records) if args.answers else FixtureCollector()
    runner = WeeklyRunner(
        store,
        collector,
        brand=load_json(Path(args.brand)),
        prompt_set=prompt_set,
        config=config,
        baseline=getattr(args, "baseline", None),
    )
    capped = {**config, "budgets": {**config["budgets"], "max_cost_usd": args.max_cost_usd}} if args.live else config
    if args.resume:
        runner.config = capped
        run = runner.resume(args.resume)
    else:
        started = runner.start_run(args.run_id)
        runner.config = capped  # the client's saved settings keep their own limit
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
