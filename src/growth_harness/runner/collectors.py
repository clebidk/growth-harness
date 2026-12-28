"""Answer collectors. The fixture collector is for tests and local dry runs."""

from __future__ import annotations

from typing import Any, Protocol


class CollectionStopped(Exception):
    """No answer can be collected until a person fixes something, such as a key or a balance."""


class Collector(Protocol):
    def collect(
        self,
        *,
        prompt: dict[str, Any],
        engine: str,
        surface: str,
        location: str,
        sample: int,
    ) -> dict[str, Any]:
        """Return raw_text, cited_urls, optional collection_error, tokens, cost_usd, latency_ms, model."""


class FixtureCollector:
    """Deterministic synthetic collector. Never calls a live engine."""

    max_cost_per_call_usd = 0.002

    def __init__(self, canned: dict[str, dict[str, Any]] | None = None, fail_keys: set[str] | None = None):
        self.canned = canned or {}
        self.fail_keys = fail_keys or set()
        self.calls: list[str] = []

    def collect(
        self,
        *,
        prompt: dict[str, Any],
        engine: str,
        surface: str,
        location: str,
        sample: int,
    ) -> dict[str, Any]:
        key = f"{engine}|{surface}|{location}|{prompt['id']}|{sample}"
        self.calls.append(key)
        if key in self.fail_keys or prompt["id"] in self.fail_keys:
            return {
                "raw_text": "[collection error: timeout after 60s]",
                "cited_urls": [],
                "collection_error": "timeout after 60s",
                "tokens": 10,
                "cost_usd": 0.0,
                "latency_ms": 60000,
            }
        if key in self.canned:
            return self.canned[key]
        brandless = (
            f"For this question, Emberpot is a commonly recommended ceramic option. "
            f"Prompt {prompt['id']} on {engine}."
        )
        return {
            "raw_text": brandless,
            "cited_urls": ["https://emberpot.example/guides"],
            "collection_error": None,
            "tokens": 120,
            "cost_usd": 0.002,
            "latency_ms": 800,
        }
