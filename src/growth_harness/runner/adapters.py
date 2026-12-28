"""Collector adapters: offline replay of recorded answers, and opt-in live hooks."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from growth_harness.schema import load_json

# A provider asks one engine or SERP API one prompt and returns raw_text, cited_urls,
# tokens, cost_usd and latency_ms. The ones that spend money are in runner/live.py.
Provider = Callable[..., dict[str, Any]]


def record_key(engine: str, surface: str, prompt_id: str, sample: int) -> str:
    return f"{engine}|{surface}|{prompt_id}|{sample}"


class ImportCollector:
    """Replay answers collected by hand or by another tool. No network, no cost.

    The file is a JSON list of records with engine, surface, prompt_id, sample,
    raw_text, cited_urls and optional collection_error.
    """

    def __init__(self, records: list[dict[str, Any]]):
        self.records = {
            record_key(r["engine"], r["surface"], r["prompt_id"], int(r.get("sample", 1))): r
            for r in records
        }

    @classmethod
    def from_file(cls, path: Path) -> "ImportCollector":
        return cls(load_json(path))

    def collect(self, *, prompt, engine, surface, location, sample) -> dict[str, Any]:
        record = self.records.get(record_key(engine, surface, prompt["id"], sample))
        if record is None:
            return {"raw_text": None, "cited_urls": [], "collection_error": "no recorded answer", "final": True}
        return {
            "raw_text": record.get("raw_text"),
            "cited_urls": list(record.get("cited_urls") or []),
            "collection_error": record.get("collection_error"),
            "model": record.get("model"),
            "collected_at": record.get("collected_at"),
            "final": True,  # reading the file again cannot help
            "tokens": 0,
            "cost_usd": 0.0,
            "latency_ms": 0,
        }


class LiveCollector:
    """Dispatch to caller-supplied providers. Dry run unless allow_live is true."""

    def __init__(
        self,
        providers: dict[str, Provider],
        *,
        max_cost_per_call_usd: float,
        allow_live: bool = False,
        backoff_s: float = 1.0,
    ):
        if allow_live and max_cost_per_call_usd < 0:
            raise ValueError("max_cost_per_call_usd cannot be negative")
        self.providers = providers
        self.allow_live = allow_live
        self.max_cost_per_call_usd = max_cost_per_call_usd if allow_live else 0.0
        self.backoff_s = backoff_s if allow_live else 0.0

    def collect(self, *, prompt, engine, surface, location, sample) -> dict[str, Any]:
        if not self.allow_live:
            return {"raw_text": None, "cited_urls": [], "collection_error": "dry run: live collection is off"}
        provider = self.providers.get(f"{engine}:{surface}") or self.providers.get(engine)
        if provider is None:
            return {"raw_text": None, "cited_urls": [], "collection_error": f"no provider for {engine}:{surface}"}
        return provider(prompt=prompt, engine=engine, surface=surface, location=location, sample=sample)
