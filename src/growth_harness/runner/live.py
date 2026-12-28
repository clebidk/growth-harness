"""Live answer collection for any client.

Each engine and surface pair in the client's settings maps to one provider here. A
`consumer_app` answer comes from a scraping service that reads the real app; an `api`
answer comes from the assistant's own paid API with web search on. They are different series.

The scraping service gives every account 5,000 free answers a month. With no money in that
account it returns an error past the allowance, so it cannot cost anything.

No system prompt is sent and search is never forced, so the assistant decides for itself.
`cited_urls` holds only what the answer cites, not every page the assistant looked at.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Mapping
from urllib.parse import urlsplit

from growth_harness.runner.adapters import LiveCollector
from growth_harness.runner.collectors import CollectionStopped
from growth_harness.runner.worksheet import copied_by_hand, split_citations

MAX_OUTPUT_TOKENS = 8000
MAX_SEARCHES = 5
# Search results are billed as input and have no hard limit, so the reserve allows for this many.
INPUT_ALLOWANCE = 60_000
TYPICAL_TOKENS = 15_000  # per API answer, mostly search results; a guess like typical_usd
BRIGHT_DATA = "https://api.brightdata.com/datasets/v3"
POLL_S = 3.0

Fetch = Callable[[str, dict[str, str], Any, float], Any]  # url, headers, body (None for a GET), timeout


class ProviderError(Exception):
    """This one answer failed. The provider did not bill for it."""


@dataclass(frozen=True)
class Engine:
    ask: Callable[..., dict[str, Any]]
    keys: tuple[str, ...]
    typical_usd: float  # a guess until a real run has been paid for
    model: str | None = None
    input_usd: float = 0.0  # per million tokens
    output_usd: float = 0.0
    search_usd: float = 0.0  # per search
    supports_city: bool = True

    @property
    def reserve_usd(self) -> float:
        if self.model is None:
            return self.typical_usd
        return self.cost(INPUT_ALLOWANCE, MAX_OUTPUT_TOKENS, MAX_SEARCHES)

    def cost(self, input_tokens: int, output_tokens: int, searches: int) -> float:
        return (input_tokens * self.input_usd + output_tokens * self.output_usd) / 1e6 + searches * self.search_usd


@dataclass(frozen=True)
class Call:
    engine: Engine
    model: str | None
    question: str
    locale: dict[str, Any]
    keys: dict[str, str]
    timeout_s: float
    fetch: Fetch

    def location(self) -> dict[str, str]:
        place = {"country": self.locale["country"]}
        if self.locale.get("city"):
            place["city"] = self.locale["city"]
        return place


def _chatgpt_api(call: Call) -> dict[str, Any]:
    data = call.fetch(
        "https://api.openai.com/v1/responses",
        {"Authorization": f"Bearer {call.keys['OPENAI_API_KEY']}"},
        {
            "model": call.model,
            "input": call.question,
            "tools": [{"type": "web_search", "user_location": {"type": "approximate", **call.location()}}],
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "max_tool_calls": MAX_SEARCHES,
            "store": False,
        },
        call.timeout_s,
    )
    text, urls = _responses_text(data)
    usage = data.get("usage") or {}
    searches = sum(
        1
        for item in data.get("output") or []
        if item.get("type") == "web_search_call" and (item.get("action") or {}).get("type", "search") == "search"
    )
    return _answer(
        call, data.get("model"), text, urls, usage.get("input_tokens"), usage.get("output_tokens"), searches,
        error=_status_error(data),
    )


def _grok_api(call: Call) -> dict[str, Any]:
    data = call.fetch(
        "https://api.grok.com/v1/responses",
        {"Authorization": f"Bearer {call.keys['XAI_API_KEY']}"},
        {
            "model": call.model,
            "input": [{"role": "user", "content": call.question}],
            "tools": [{"type": "web_search", "user_location": {"type": "approximate", **call.location()}}],
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "store": False,
        },
        call.timeout_s,
    )
    # The top-level `citations` list is every page seen, so only the inline annotations are used.
    text, urls = _responses_text(data)
    usage = data.get("usage") or {}
    ticks = usage.get("cost_in_usd_ticks")
    return _answer(
        call, data.get("model"), text, urls, usage.get("input_tokens"), usage.get("output_tokens"), MAX_SEARCHES,
        cost=None if ticks is None else ticks / 1e10,
        error=_status_error(data),
    )


def _perplexity_api(call: Call) -> dict[str, Any]:
    data = call.fetch(
        "https://api.perplexity.ai/v1/agent",
        {"Authorization": f"Bearer {call.keys['PERPLEXITY_API_KEY']}"},
        {
            "effort": call.model,  # Perplexity picks the model behind each effort level
            "input": call.question,
            "tools": [{"type": "web_search", "user_location": call.location()}],
            "max_output_tokens": MAX_OUTPUT_TOKENS,
        },
        call.timeout_s,
    )
    text, _ = _responses_text(data)
    results = {
        str(result.get("id")): result.get("url")
        for item in data.get("output") or []
        if item.get("type") == "search_results"
        for result in item.get("results") or []
    }
    # Citations are [1] or [web:1] markers that point at a search result's id.
    markers = re.findall(r"\[(?:web:)?(\d+)\]", text or "")
    usage = data.get("usage") or {}
    return _answer(
        call, data.get("model"), text, [results.get(marker) for marker in markers],
        usage.get("input_tokens"), usage.get("output_tokens"), MAX_SEARCHES,
        cost=(usage.get("cost") or {}).get("total_cost"),
        error=_status_error(data),
    )


def _gemini_api(call: Call) -> dict[str, Any]:
    data = call.fetch(
        "https://generativelanguage.googleapis.com/v1beta/interactions",
        {"x-goog-api-key": call.keys["GEMINI_API_KEY"]},
        {
            "model": call.model,
            "input": call.question,
            "tools": [{"type": "google_search"}],
            "generation_config": {"max_output_tokens": MAX_OUTPUT_TOKENS},
            "store": False,
        },
        call.timeout_s,
    )
    texts, urls, searches = [], [], 0
    for step in data.get("steps") or []:
        if step.get("type") == "google_search_call":
            searches += len((step.get("arguments") or {}).get("queries") or [])
        if step.get("type") == "model_output":
            for part in step.get("content") or []:
                texts.append(part.get("text") or "")
                urls += [_google_source(note) for note in part.get("annotations") or [] if note.get("type") == "url_citation"]
    usage = data.get("usage") or {}
    return _answer(
        call, data.get("model"), "".join(texts), urls,
        (usage.get("total_input_tokens") or 0) + (usage.get("total_tool_use_tokens") or 0),
        (usage.get("total_output_tokens") or 0) + (usage.get("total_thought_tokens") or 0),
        searches,
        error=_status_error(data),
    )


def _claude_api(call: Call, client: Any = None) -> dict[str, Any]:
    try:
        import anthropic
    except ImportError as exc:
        raise CollectionStopped("install the judge extra for Claude: pip install 'growth-harness[judge]'") from exc
    # The runner does the retrying, so that each paid attempt is counted.
    client = client or anthropic.Anthropic(
        api_key=call.keys["ANTHROPIC_API_KEY"], timeout=call.timeout_s, max_retries=0
    )
    tool = {
        "type": "web_search_20260318",
        "name": "web_search",
        "max_uses": MAX_SEARCHES,
        "allowed_callers": ["direct"],
        "user_location": {"type": "approximate", **call.location()},
    }
    messages: list[dict[str, Any]] = [{"role": "user", "content": call.question}]
    blocks: list[Any] = []
    input_tokens = output_tokens = searches = 0
    for _ in range(4):
        try:
            response = client.messages.create(
                model=call.model, max_tokens=MAX_OUTPUT_TOKENS, tools=[tool], messages=messages
            )
        except anthropic.APITimeoutError as exc:
            raise TimeoutError("timed out waiting for Claude") from exc
        except anthropic.APIStatusError as exc:
            if input_tokens:  # earlier parts of this turn were billed
                raise
            _raise_http(exc.status_code, str(exc.message), call.keys)
        blocks += response.content
        usage = response.usage
        input_tokens += (
            usage.input_tokens + (usage.cache_creation_input_tokens or 0) + (usage.cache_read_input_tokens or 0)
        )
        output_tokens += usage.output_tokens
        searches += usage.server_tool_use.web_search_requests if usage.server_tool_use else 0
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})
    texts = [block for block in blocks if block.type == "text"]
    return _answer(
        call, response.model, "".join(block.text for block in texts),
        [getattr(note, "url", None) for block in texts for note in block.citations or []],
        input_tokens, output_tokens, searches,
        error=None if response.stop_reason == "end_turn" else f"answer stopped early: {response.stop_reason}",
    )


def _scraped_app(dataset: str, page: str) -> Callable[[Call], dict[str, Any]]:
    def ask(call: Call) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {call.keys['BRIGHTDATA_API_KEY']}"}
        deadline = time.monotonic() + call.timeout_s
        data = call.fetch(
            f"{BRIGHT_DATA}/scrape?dataset_id={dataset}&format=json",
            headers,
            {"input": [{"url": page, "prompt": call.question, "country": call.locale["country"].lower()}]},
            call.timeout_s,
        )
        if isinstance(data, dict) and data.get("snapshot_id"):  # still working after a minute
            data = _wait_for_snapshot(call, headers, data["snapshot_id"], deadline)
        record = (data[0] if data else {}) if isinstance(data, list) else data
        error = record.get("error") or record.get("error_message")
        served_from = record.get("country")
        if not error and served_from and served_from.upper() != call.locale["country"].upper():
            error = f"asked from {served_from}, not {call.locale['country']}"
        # Some replies also list pages the assistant only looked at, marked as not cited.
        urls = [source.get("url") for source in record.get("citations") or [] if source.get("cited") is not False]
        text, _ = split_citations(record.get("answer_text_markdown") or record.get("answer_text") or "")
        return _answer(call, record.get("model"), text, urls, 0, 0, 0, cost=0.0, error=error)

    return ask


def _wait_for_snapshot(call: Call, headers: dict[str, str], snapshot: str, deadline: float) -> Any:
    while time.monotonic() < deadline:
        status = call.fetch(f"{BRIGHT_DATA}/progress/{snapshot}", headers, None, 30).get("status")
        if status == "ready":
            return call.fetch(f"{BRIGHT_DATA}/snapshot/{snapshot}?format=json", headers, None, 30)
        if status == "failed":
            raise ProviderError("the scraping service could not get this answer")
        time.sleep(POLL_S)
    raise ProviderError("timed out waiting for the scraping service")


# Prices per million tokens and per search, read from each service's price page on 2026-12-28.
ENGINES: dict[str, Engine] = {
    "chatgpt:consumer_app": Engine(
        _scraped_app("gd_m7aof0k82r803d5bjm", "https://chatgpt.com/"), ("BRIGHTDATA_API_KEY",), 0.0, supports_city=False
    ),
    "gemini:consumer_app": Engine(
        _scraped_app("gd_mbz66arm2mf9cu856y", "https://gemini.google.com/"), ("BRIGHTDATA_API_KEY",), 0.0, supports_city=False
    ),
    # chat-latest follows the model ChatGPT itself uses, so it changes when the app does.
    "chatgpt:api": Engine(_chatgpt_api, ("OPENAI_API_KEY",), 0.13, "chat-latest", 5.0, 30.0, 0.01),
    # 2027 price; half that until the end of 2026.
    "gemini:api": Engine(
        _gemini_api, ("GEMINI_API_KEY",), 0.04, "gemini-3.8-flash", 1.5, 7.5, 0.014, supports_city=False
    ),
    "perplexity:api": Engine(_perplexity_api, ("PERPLEXITY_API_KEY",), 0.01, "fast", 0.2, 1.0, 0.0025),
    # The free Claude app's default model.
    "claude:api": Engine(_claude_api, ("ANTHROPIC_API_KEY",), 0.08, "claude-sonnet-5-6", 2.0, 10.0, 0.01),
    "grok:api": Engine(_grok_api, ("XAI_API_KEY",), 0.05, "grok-4.7", 2.0, 6.0, 0.005),
}


def series(engine: Mapping[str, Any]) -> str:
    return f"{engine['engine']}:{engine['surface']}"


def with_models(engines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Write each engine's model down, so the run records what was asked for."""
    filled = []
    for engine in engines:
        known = ENGINES.get(series(engine))
        model = engine.get("model") or (known.model if known else None)
        filled.append({**engine, "model": model} if model else dict(engine))
    return filled


def problems(engines: list[dict[str, Any]], locale: dict[str, Any], env: Mapping[str, str]) -> list[str]:
    """Everything that would stop collection, found before any money is spent."""
    found = []
    for engine in engines:
        name = series(engine)
        known = ENGINES.get(name)
        if known is None:
            by_hand = "copy this app by hand with the worksheet command, then add --answers"
            other = f"no live collector; use one of {', '.join(sorted(ENGINES))}"
            found.append(f"{name}: {by_hand if copied_by_hand(engine) else other}")
            continue
        missing = [key for key in known.keys if not env.get(key)]
        if missing:
            found.append(f"{name}: set {' and '.join(missing)}")
        if engine.get("model") and known.model is None:
            found.append(f"{name}: the app chooses its own model; remove 'model'")
        elif engine.get("model") not in (None, known.model):
            found.append(f"{name}: no price known for model {engine['model']}; use {known.model}")
        if locale.get("city") and not known.supports_city:
            found.append(f"{name}: can only ask from a country, not from {locale['city']}")
    return found


def plan(engines: list[dict[str, Any]], questions: int) -> dict[str, Any]:
    rows = []
    for engine in with_models(engines):
        known = ENGINES.get(series(engine))
        rows.append(
            {
                "series": series(engine),
                "model": engine.get("model"),
                "answers": questions,
                "estimated_usd": round(known.typical_usd * questions, 2) if known else None,
                "estimated_tokens": TYPICAL_TOKENS * questions if known and known.model else 0,
            }
        )
    return {
        "answers": questions * len(rows),
        "estimated_usd": round(sum(row["estimated_usd"] or 0 for row in rows), 2),
        "estimated_tokens": sum(row["estimated_tokens"] for row in rows),
        "engines": rows,
    }


def build_collector(
    engines: list[dict[str, Any]],
    locale: dict[str, Any],
    env: Mapping[str, str],
    *,
    timeout_s: float,
    fetch: Fetch | None = None,
) -> LiveCollector:
    found = problems(engines, locale, env)
    if found:
        raise ValueError("live collection is not ready: " + "; ".join(found))

    def provider(engine: dict[str, Any]) -> Callable[..., dict[str, Any]]:
        known = ENGINES[series(engine)]
        keys = {key: env[key] for key in known.keys}

        def ask(*, prompt: dict[str, Any], **_: Any) -> dict[str, Any]:
            started = time.monotonic()
            try:
                result = known.ask(
                    Call(known, engine.get("model"), prompt["text"], locale, keys, timeout_s, fetch or fetch_json)
                )
            except ProviderError as exc:
                result = {"raw_text": None, "cited_urls": [], "collection_error": str(exc), "cost_usd": 0.0}
            result["latency_ms"] = int((time.monotonic() - started) * 1000)
            return result

        return ask

    engines = with_models(engines)
    return LiveCollector(
        {series(engine): provider(engine) for engine in engines},
        max_cost_per_call_usd=max(ENGINES[series(engine)].reserve_usd for engine in engines),
        allow_live=True,
        backoff_s=5.0,
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None  # a redirect could carry the key to another host


def fetch_json(url: str, headers: dict[str, str], body: Any, timeout_s: float) -> Any:
    request = urllib.request.Request(
        url,
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "growth-harness", **headers},
        method="GET" if body is None else "POST",
    )
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout_s) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        _raise_http(exc.code, exc.read().decode("utf-8", "replace"), headers)


def _raise_http(status: int, message: str, secrets: Mapping[str, str]) -> None:
    for secret in secrets.values():
        for part in secret.split():
            message = message.replace(part, "***")
    text = f"HTTP {status}: {' '.join(message.split())[:300]}"
    # A bad key, no credit or an unknown model fails every question, so stop the run instead.
    if status in {401, 402, 403, 404} or "insufficient_quota" in message or "credit balance" in message:
        raise CollectionStopped(text)
    raise ProviderError(text)


def _responses_text(data: dict[str, Any]) -> tuple[str, list[str | None]]:
    """Text and cited links from an OpenAI-style `output` list."""
    parts = [
        part
        for item in data.get("output") or []
        if item.get("type") == "message"
        for part in item.get("content") or []
        if part.get("type") == "output_text"
    ]
    urls = [
        note.get("url")
        for part in parts
        for note in part.get("annotations") or []
        if note.get("type") == "url_citation"
    ]
    return "".join(part.get("text") or "" for part in parts), urls


def _status_error(data: dict[str, Any]) -> str | None:
    status = data.get("status", "completed")
    if status == "completed":
        return None
    detail = data.get("incomplete_details") or data.get("error") or ""
    return f"answer stopped early: {status} {json.dumps(detail) if detail else ''}".strip()


def _google_source(note: dict[str, Any]) -> str | None:
    """Google may return its own redirect link; the real site is then only in the title."""
    url, title = note.get("url") or "", (note.get("title") or "").strip()
    if urlsplit(url).hostname == "vertexaisearch.cloud.google.com" and re.fullmatch(r"[\w-]+(\.[\w-]+)+", title):
        return f"https://{title}/"
    return url


def _answer(
    call: Call,
    model: str | None,
    text: str | None,
    urls: list[str | None],
    input_tokens: int | None,
    output_tokens: int | None,
    searches: int,
    *,
    cost: float | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    if cost is None:
        # No usage reported means the bill is unknown, so assume the reserve.
        known = input_tokens is not None and output_tokens is not None
        cost = call.engine.cost(input_tokens, output_tokens, searches) if known else call.engine.reserve_usd
    return {
        "raw_text": text,
        "cited_urls": list(dict.fromkeys(url for url in urls if url)),
        "collection_error": error,
        "model": model or call.model,
        "tokens": (input_tokens or 0) + (output_tokens or 0),
        "cost_usd": cost,
    }
