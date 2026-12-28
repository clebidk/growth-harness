"""A page for copying answers out of the real apps by hand, and the checks on what comes back.

The page is one file with no server and no network calls of its own. It opens in any browser,
keeps its progress there, and downloads a file that `weekly --answers` reads.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from growth_harness.runner.answer_files import read_answers
from growth_harness.validators.failure_classify import NOT_SHOWN, classify_answer

# How to reach a clean chat in each app: no history, no personal settings.
# The surface is consumer_app unless it says otherwise.
APPS: dict[str, dict[str, Any]] = {
    "google": {
        "label": "Google AI Overviews",
        "surface": "ai_overviews",
        "url": "https://www.google.com/",
        "how": (
            "Search signed out, in a private window, once per question. Let the AI Overview finish and press “Show more”. "
            "Copy only the overview, not AI Mode or the results below it. If Google shows no overview, or says one is "
            "not available, choose “Google showed no AI Overview” below. Do not search again to get one."
        ),
        "own_hosts": ["www.google.com"],
    },
    "chatgpt": {
        "label": "ChatGPT",
        "url": "https://chatgpt.com/?temporary-chat=true",
        "how": "Use a temporary chat, a new one for every question. Copy only the sources listed as citations, not “More”.",
        "own_hosts": ["chatgpt.com", "openai.com"],
    },
    "perplexity": {
        "label": "Perplexity",
        "url": "https://www.perplexity.ai/",
        "how": "Stay signed out, or use an incognito thread. Ask each question in a new thread with the default search.",
        "own_hosts": ["perplexity.ai"],
    },
    "gemini": {
        "label": "Gemini",
        "url": "https://gemini.google.com/app",
        "how": "Use a temporary chat, a new one for every question.",
        "own_hosts": ["gemini.google.com"],
    },
    "claude": {
        "label": "Claude",
        "url": "https://claude.ai/new",
        "how": "Use an incognito chat, a new one for every question. Leave web search on and the model on its default.",
        "own_hosts": ["claude.ai"],
    },
    "grok": {
        "label": "Grok",
        "url": "https://grok.com/",
        "how": "Use a private chat, a new one for every question. Leave the model on its default.",
        "own_hosts": ["grok.com", "x.ai"],
    },
    "copilot": {
        "label": "Copilot",
        "url": "https://copilot.microsoft.com/",
        "how": "Stay signed out if you can. Start a new chat for every question.",
        "own_hosts": ["copilot.microsoft.com"],
    },
}


def copied_by_hand(engine: dict[str, Any]) -> bool:
    """Whether the page has instructions for this assistant on this surface."""
    app = APPS.get(engine["engine"])
    return app is not None and engine["surface"] == app.get("surface", "consumer_app")


def build_worksheet(
    brand: dict[str, Any], config: dict[str, Any], prompt_set: dict[str, Any], engines: list[str], label: str
) -> str:
    unknown = [engine for engine in engines if engine not in APPS]
    if unknown:
        raise ValueError(f"no app to open for {', '.join(unknown)}; known: {', '.join(APPS)}")
    if not engines:
        raise ValueError("no assistant left to copy by hand; name some with --engines")
    data = {
        "business_id": config["business_id"],
        "name": brand["name"],
        "prompt_set_id": prompt_set["id"],
        "prompt_set_version": prompt_set["version"],
        "label": label,
        "not_shown": NOT_SHOWN,
        "engines": [{"engine": engine, "surface": "consumer_app", **APPS[engine]} for engine in engines],
        "questions": [{"id": prompt["id"], "text": prompt["text"]} for prompt in prompt_set["prompts"]],
    }
    template = Path(__file__).with_name("worksheet.html").read_text(encoding="utf-8")
    return template.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))


def load_answers(path: Path, config: dict[str, Any], prompt_set: dict[str, Any]) -> list[dict[str, Any]]:
    """Read recorded answers, one JSON file or a folder of .md files, and refuse any that do not fit this client's questions."""
    path = Path(path)
    content = read_answers(path) if path.is_dir() else json.loads(path.read_text(encoding="utf-8"))
    if isinstance(content, list):
        records = content
    else:
        for field, expected in (
            ("business_id", config["business_id"]),
            ("prompt_set_id", prompt_set["id"]),
            ("prompt_set_version", prompt_set["version"]),
        ):
            if content.get(field) != expected:
                raise ValueError(f"{path}: {field} is {content.get(field)!r}, expected {expected!r}")
        records = content["answers"]
    texts = {prompt["id"]: prompt["text"] for prompt in prompt_set["prompts"]}
    changed = sorted(
        {r["prompt_id"] for r in records if "question" in r and r["question"] != texts.get(r["prompt_id"])}
    )
    if changed:
        raise ValueError(f"{path}: the question changed after it was asked: {', '.join(changed)}")
    misplaced = sorted(
        f"{r['engine']} {r['prompt_id']}"
        for r in records
        if r.get("surface") != "ai_overviews"
        and classify_answer(None, collector_error=r.get("collection_error"))["failure_class"] == "not_shown"
    )
    if misplaced:
        raise ValueError(f"{path}: only AI Overviews can be recorded as {NOT_SHOWN!r}: {', '.join(misplaced)}")
    return [_tidy(record) if record.get("collected_by") == "hand" else record for record in records]


def missing_answers(
    records: list[dict[str, Any]], engines: list[dict[str, Any]], prompt_set: dict[str, Any]
) -> list[str]:
    have = {(r["engine"], r["surface"], r["prompt_id"]) for r in records if r.get("raw_text") or r.get("collection_error")}
    return [
        f"{engine['engine']} {prompt['id']}"
        for engine in engines
        for prompt in prompt_set["prompts"]
        if (engine["engine"], engine["surface"], prompt["id"]) not in have
    ]


_DEFINITION = re.compile(r'^[ \t]*\[([^\]\n]+)\]:[ \t]+<?(https?://[^\s>]+)>?(?:[ \t]+"[^\n]*")?[ \t]*$', re.MULTILINE)
_REFERENCE = r"\[[^\]\n]*\]\[[^\]\n]+\]"
_INLINE = r"\[[^\]\n]*\]\(https?://[^\s)]+\)"
_CITATION = re.compile(rf"[ \t]*\((?:{_REFERENCE}|{_INLINE})(?:[,;]?[ \t]*(?:{_REFERENCE}|{_INLINE}))*\)")


def split_citations(text: str) -> tuple[str, list[str]]:
    """Move copied citations out of the text, and return their links.

    Copying can turn a source chip into `([Site name][1])`. Left in, a cited site would also
    count as the brand being named in the answer.
    """
    urls = [url for _, url in _DEFINITION.findall(text)]
    for citation in _CITATION.findall(text):
        urls += re.findall(r"https?://[^\s)]+", citation)
    return _DEFINITION.sub("", _CITATION.sub("", text)).strip(), urls


def _tidy(record: dict[str, Any]) -> dict[str, Any]:
    if not record.get("raw_text"):
        return record
    text, urls = split_citations(record["raw_text"])
    return {**record, "raw_text": text, "cited_urls": list(dict.fromkeys([*(record.get("cited_urls") or []), *urls]))}
