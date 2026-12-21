"""Claude as the judge. Spends nothing unless the caller sets a dollar cap above zero."""

from __future__ import annotations

import os
from typing import Any

from growth_harness.scoring.llm_judge import JUDGE_OUTPUT_SCHEMA

DEFAULT_MODEL = "claude-opus-5-6"
MODEL_ENV = "GROWTH_HARNESS_JUDGE_MODEL"
# USD per million tokens: (input, output).
PRICES = {
    "claude-opus-5-6": (4.0, 20.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
MAX_TOKENS = 8000


class JudgeBudgetExceeded(RuntimeError):
    pass


class JudgeError(RuntimeError):
    pass


class ClaudeJudgeClient:
    """JudgeClient backed by the official SDK. Credentials come from the SDK's own lookup."""

    def __init__(
        self,
        *,
        max_cost_usd: float = 0.0,
        model: str | None = None,
        effort: str = "low",
        sdk: Any = None,
    ):
        self.model = model or os.environ.get(MODEL_ENV) or DEFAULT_MODEL
        if self.model not in PRICES:
            raise ValueError(f"no price known for {self.model}; use one of {sorted(PRICES)}")
        self.max_cost_usd = max_cost_usd
        self.effort = effort
        self.spent_usd = 0.0
        self.calls = 0
        self._sdk = sdk

    def worst_case_usd(self, prompt: str) -> float:
        input_price, output_price = PRICES[self.model]
        # One token per byte overstates input, which is the safe direction.
        return (len(prompt.encode("utf-8")) + 2000) / 1e6 * input_price + MAX_TOKENS / 1e6 * output_price

    def complete(self, prompt: str) -> str:
        reserve = self.worst_case_usd(prompt)
        if self.spent_usd + reserve > self.max_cost_usd:
            raise JudgeBudgetExceeded(
                f"next call could cost ${reserve:.4f}; spent ${self.spent_usd:.4f} of ${self.max_cost_usd:.2f}"
            )
        if self._sdk is None:
            try:
                import anthropic
            except ImportError as exc:
                raise JudgeError("install the judge extra: pip install 'growth-harness[judge]'") from exc
            self._sdk = anthropic.Anthropic()
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": JUDGE_OUTPUT_SCHEMA},
            },
        }
        if self.model == DEFAULT_MODEL:
            request["betas"] = ["server-side-fallback-2026-07-01"]
            request["fallbacks"] = "default"
        self.calls += 1
        try:
            response = self._sdk.beta.messages.create(**request)
        except Exception:
            self.spent_usd += reserve  # billing unknown, so assume the worst
            raise
        input_price, output_price = PRICES.get(response.model, PRICES[self.model])
        self.spent_usd += (
            response.usage.input_tokens * input_price + response.usage.output_tokens * output_price
        ) / 1e6
        if response.stop_reason != "end_turn":
            raise JudgeError(f"judge stopped with {response.stop_reason}")
        texts = [block.text for block in response.content if block.type == "text"]
        if not texts:
            raise JudgeError("judge returned no text")
        return texts[-1]
