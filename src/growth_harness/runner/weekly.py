"""Checkpointed, resumable weekly runner with per-answer state."""

from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from growth_harness.client import identity_errors
from growth_harness.observability.trace import add_cost, budget_exceeded, finish_trace, start_trace
from growth_harness.runner.collectors import CollectionStopped, Collector
from growth_harness.scoring.baseline import score_answer
from growth_harness.store import Store
from growth_harness.validators.failure_classify import classify_answer
from growth_harness.validators.prompt_lint import lint_prompt_set


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _answer_id() -> str:
    return f"ans-{uuid.uuid4().hex[:12]}"


class BudgetExhausted(Exception):
    """The next collector call could exceed the run budget."""


def _reserve(collector: Any) -> float:
    return float(getattr(collector, "max_cost_per_call_usd", 0.0))


class WeeklyRunner:
    def __init__(
        self,
        store: Store,
        collector: Collector,
        *,
        brand: dict[str, Any],
        prompt_set: dict[str, Any],
        config: dict[str, Any],
        scorer: Callable[..., dict[str, Any]] = score_answer,
        sleep: Callable[[float], None] = time.sleep,
        baseline: int | None = None,
    ):
        self.store = store
        self.collector = collector
        self.brand = brand
        self.prompt_set = prompt_set
        self.config = config
        self.prompts = {prompt["id"]: prompt for prompt in prompt_set["prompts"]}
        self.scorer = scorer
        self.sleep = sleep
        self.baseline = baseline

    def start_run(self, run_id: str | None = None, kind: str = "weekly") -> dict[str, Any]:
        lint = lint_prompt_set(self.prompt_set, self.brand)
        if not lint.ok:
            raise ValueError("prompt-lint failed; refusing to collect:\n" + "\n".join(lint.errors))
        mismatches = identity_errors(self.brand, self.config, self.prompt_set)
        if mismatches:
            raise ValueError("brand, questions and settings do not match: " + "; ".join(mismatches))
        others = self.store.business_ids() - {self.config["business_id"]}
        if others:
            raise ValueError(f"this database belongs to another client: {', '.join(sorted(others))}")
        if run_id and self.store.get_run(run_id):
            raise ValueError(f"run {run_id} already exists; resume it or choose a new id")
        run_id = run_id or f"run-{uuid.uuid4().hex[:10]}"
        location = self.config["locale"]["location_label"]
        run = {
            "id": run_id,
            "business_id": self.config["business_id"],
            "prompt_set_id": self.prompt_set["id"],
            "prompt_set_version": self.prompt_set["version"],
            "kind": kind,
            "status": "running",
            "location": location,
            "engines": self.config["engines"],
            "samples_default": 1,
            "started_at": _now(),
            "finished_at": None,
            "checkpoint": {"last_answer_key": None, "completed": 0},
            "notes": "Synthetic or collected answers. Failures are not visibility misses.",
        }
        if self.baseline is not None:
            run["baseline"] = self.baseline
        self.store.put_brand(self.brand)
        self.store.put_prompt_set(self.prompt_set)
        self.store.put_business_config(self.config)
        self.store.put_run(run)
        self._ensure_pending_answers(run)
        return run

    def resume(self, run_id: str) -> dict[str, Any]:
        run = self.store.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        if run["business_id"] != self.config["business_id"]:
            raise ValueError(f"run {run_id} belongs to another client: {run['business_id']}")
        used = (run["prompt_set_id"], run["prompt_set_version"])
        if used != (self.prompt_set["id"], self.prompt_set["version"]):
            raise ValueError(f"run {run_id} used question set {used[0]} version {used[1]}; resume it with that set")
        if run.get("baseline") != self.baseline:
            raise ValueError(
                f"run {run_id} belongs to baseline {run.get('baseline')}, not {self.baseline}; start a new run"
            )
        run["status"] = "running"
        self.store.put_run(run)
        return self.execute(run_id)

    def execute(self, run_id: str) -> dict[str, Any]:
        run = self.store.get_run(run_id)
        if run is None:
            raise KeyError(run_id)
        trace = start_trace(self.store, run_id, "ask-score")
        max_retries = int(self.config.get("max_retries") or 0)
        latency_cap = int(self.config["budgets"]["max_latency_ms_per_answer"])

        for answer in self.store.list_answers(run_id):
            if answer["state"] == "scored":
                continue
            if answer["state"] == "failed" and int(answer.get("retry_count") or 0) > max_retries:
                continue
            if answer["state"] in {"pending", "failed", "collected"}:
                if answer["state"] != "collected":
                    try:
                        answer = self._collect_one(answer, max_retries, latency_cap, trace)
                    except (BudgetExhausted, CollectionStopped) as exc:
                        run["status"] = "paused"
                        run["notes"] = str(exc)
                        self.store.put_run(run)
                        finish_trace(self.store, trace)
                        return run
                if answer["state"] == "collected":
                    self._score_one(answer)
            traces = self.store.list_traces(run_id)
            reason = budget_exceeded(self.config, traces)
            if reason:
                run["status"] = "paused"
                run["notes"] = reason
                run["checkpoint"] = {
                    "last_answer_key": _key(answer),
                    "completed": _completed_count(self.store, run_id),
                }
                self.store.put_run(run)
                finish_trace(self.store, trace)
                return run
            run["checkpoint"] = {
                "last_answer_key": _key(answer),
                "completed": _completed_count(self.store, run_id),
            }
            self.store.put_run(run)

        remaining = [
            answer
            for answer in self.store.list_answers(run_id)
            if answer["state"] not in {"scored", "failed"}
        ]
        run["status"] = "completed" if not remaining else "paused"
        run["finished_at"] = _now() if run["status"] == "completed" else None
        self.store.put_run(run)
        finish_trace(self.store, trace)
        return run

    def rerun_answer(
        self,
        run_id: str,
        *,
        engine: str,
        surface: str,
        location: str,
        prompt_id: str,
        sample: int,
    ) -> dict[str, Any]:
        existing = self.store.get_answer_by_key(run_id, engine, surface, location, prompt_id, sample)
        if existing is None:
            raise KeyError("answer key not found")
        existing["state"] = "pending"
        existing["retry_count"] = 0
        existing["failure_class"] = None
        existing["collection_error"] = None
        self.store.put_answer(existing)
        max_retries = int(self.config.get("max_retries") or 0)
        latency_cap = int(self.config["budgets"]["max_latency_ms_per_answer"])
        trace = start_trace(self.store, run_id, "rerun-answer")
        try:
            collected = self._collect_one(existing, max_retries, latency_cap, trace)
        finally:
            finish_trace(self.store, trace)
        if collected["state"] == "collected":
            self._score_one(collected)
        stored = self.store.get_answer_by_key(run_id, engine, surface, location, prompt_id, sample)
        assert stored is not None
        return stored

    def _ensure_pending_answers(self, run: dict[str, Any]) -> None:
        location = run["location"]
        for engine_cfg in self.config["engines"]:
            for prompt in self.prompt_set["prompts"]:
                sample = 1
                existing = self.store.get_answer_by_key(
                    run["id"],
                    engine_cfg["engine"],
                    engine_cfg["surface"],
                    location,
                    prompt["id"],
                    sample,
                )
                if existing:
                    continue
                self.store.put_answer(
                    {
                        "id": _answer_id(),
                        "run_id": run["id"],
                        "engine": engine_cfg["engine"],
                        "surface": engine_cfg["surface"],
                        "location": location,
                        "prompt_id": prompt["id"],
                        "sample": sample,
                        "state": "pending",
                        "raw_text": None,
                        "cited_urls": [],
                        "collected_at": None,
                        "failure_class": None,
                        "retry_count": 0,
                        "collection_error": None,
                    }
                )

    def _collect_one(
        self,
        answer: dict[str, Any],
        max_retries: int,
        latency_cap: int,
        trace: dict[str, Any],
    ) -> dict[str, Any]:
        prompt = self.prompts[answer["prompt_id"]]
        attempts = int(answer.get("retry_count") or 0)
        while True:
            self._check_budget_before_call(answer["run_id"])
            try:
                result = self.collector.collect(
                    prompt=prompt,
                    engine=answer["engine"],
                    surface=answer["surface"],
                    location=answer["location"],
                    sample=answer["sample"],
                )
            except CollectionStopped:
                raise
            except Exception as exc:  # a broken adapter is a failure record, not a crash
                result = {
                    "raw_text": None,
                    "collection_error": f"collector error: {type(exc).__name__}: {exc}",
                    # Unknown whether the call billed, so charge the declared maximum.
                    "cost_usd": _reserve(self.collector),
                }
            add_cost(
                trace,
                tokens=int(result.get("tokens") or 0),
                cost_usd=float(result.get("cost_usd") or 0.0),
                event=f"collect {_key(answer)}",
            )
            # Persist now so the budget check sees spend from the run in progress.
            self.store.put_trace(trace)
            latency = int(result.get("latency_ms") or 0)
            error = result.get("collection_error")
            if latency > latency_cap and not error:
                error = f"timeout: latency {latency}ms exceeded cap {latency_cap}ms"
            classification = classify_answer(result.get("raw_text"), collector_error=error)
            answer["raw_text"] = result.get("raw_text")
            answer["cited_urls"] = list(result.get("cited_urls") or [])
            answer["collected_at"] = result.get("collected_at") or _now()
            if result.get("model"):
                answer["model"] = result["model"]
            answer["collection_error"] = error
            if classification["is_failure"]:
                not_shown = classification["failure_class"] == "not_shown"
                final = result.get("final") or not_shown  # asking again would pick the luckier result
                attempts = max(attempts, max_retries) + 1 if final else attempts + 1
                answer["retry_count"] = attempts
                answer["failure_class"] = classification["failure_class"]
                answer["state"] = "failed"
                stored = self.store.put_answer(answer)
                if not_shown:
                    return stored
                if attempts > max_retries:
                    self.store.put_dead_letter(
                        {
                            "id": f"dl-{stored['id']}",
                            "run_id": stored["run_id"],
                            "answer_id": stored["id"],
                            "failure_class": classification["failure_class"],
                            "retry_count": attempts,
                            "key": _key(stored),
                        }
                    )
                    return stored
                backoff = float(getattr(self.collector, "backoff_s", 0.0))
                if backoff:
                    self.sleep(min(backoff * 2 ** (attempts - 1), 30.0))
                continue
            answer["retry_count"] = attempts
            answer["failure_class"] = None
            answer["state"] = "collected"
            return self.store.put_answer(answer)

    def _check_budget_before_call(self, run_id: str) -> None:
        budgets = self.config["budgets"]
        traces = self.store.list_traces(run_id)
        tokens = sum(int(trace.get("tokens") or 0) for trace in traces)
        cost = sum(float(trace.get("cost_usd") or 0.0) for trace in traces)
        if tokens >= budgets["max_tokens"]:
            raise BudgetExhausted(f"token budget exhausted: {tokens} of {budgets['max_tokens']}")
        if cost + _reserve(self.collector) > budgets["max_cost_usd"] + 1e-9:
            raise BudgetExhausted(
                f"cost budget exhausted: {cost:.4f} spent of {budgets['max_cost_usd']}"
            )

    def _score_one(self, answer: dict[str, Any]) -> None:
        prompt = self.prompts[answer["prompt_id"]]
        score = self.scorer(answer, self.brand, prompt)
        self.store.put_score(score)
        answer["state"] = "scored"
        self.store.put_answer(answer)


def _key(answer: dict[str, Any]) -> str:
    return "|".join(
        [
            answer["run_id"],
            answer["engine"],
            answer["surface"],
            answer["location"],
            answer["prompt_id"],
            str(answer["sample"]),
        ]
    )


def _completed_count(store: Store, run_id: str) -> int:
    return sum(1 for answer in store.list_answers(run_id) if answer["state"] in {"scored", "failed"})
