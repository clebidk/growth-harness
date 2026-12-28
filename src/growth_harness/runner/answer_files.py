"""One Markdown file per answer: readable by a person, writable by an agent, scored by `weekly`.

The header holds one `name: value` per line, each value written as JSON (which is also valid
YAML). Everything after the header is the assistant's answer, word for word.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

HEAD = ("business_id", "prompt_set_id", "prompt_set_version")
FIELDS = (
    "engine", "surface", "prompt_id", "question", "sample", "model",
    "collected_at", "collected_by", "collection_error", "cited_urls",
)
REQUIRED = (*HEAD, "engine", "surface", "prompt_id", "question", "model", "collected_at", "cited_urls")


def save_answers(records: list[dict[str, Any]], head: dict[str, Any], folder: Path) -> list[Path]:
    """Write each answer to ENGINE/PROMPT_ID.md. Never replaces a file that says something else."""
    pages: dict[Path, str] = {}
    for record in records:
        sample = int(record.get("sample") or 1)
        name = record["prompt_id"] + (f"-{sample}" if sample > 1 else "") + ".md"
        path = folder / record["engine"] / name
        if path in pages:
            raise ValueError(f"two answers for {record['engine']} {record['prompt_id']}")
        pages[path] = _page({**head, **record, "sample": sample})
    changed = [str(path) for path, page in pages.items() if path.exists() and path.read_text(encoding="utf-8") != page]
    if changed:
        raise ValueError(f"already saved with other content, nothing written: {', '.join(changed[:5])}")
    for path, page in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page, encoding="utf-8")
    return list(pages)


def read_answers(folder: Path) -> dict[str, Any]:
    """Read a folder written by `save_answers`, or by an agent following the same format."""
    paths = sorted(folder.rglob("*.md"))
    if not paths:
        raise ValueError(f"{folder}: no .md answers here")
    records = [_read(path) for path in paths]
    seen: dict[tuple, Path] = {}
    for path, record in zip(paths, records):
        key = (record["engine"], record["surface"], record["prompt_id"], record["sample"])
        if key in seen:
            raise ValueError(f"{path} and {seen[key]} hold the same answer")
        seen[key] = path
        for field in HEAD:
            if record[field] != records[0][field]:
                raise ValueError(f"{path}: {field} differs from {paths[0]}")
    return {**{field: records[0][field] for field in HEAD}, "answers": records}


def _page(record: dict[str, Any]) -> str:
    lines = [f"{field}: {json.dumps(record.get(field), ensure_ascii=False)}" for field in (*HEAD, *FIELDS)]
    return "\n".join(["---", *lines, "---", "", (record.get("raw_text") or "").strip(), ""])


def _read(path: Path) -> dict[str, Any]:
    start, _, rest = path.read_text(encoding="utf-8").partition("\n")
    header, end, text = rest.partition("\n---\n")
    if start.strip() != "---" or not end:
        raise ValueError(f"{path}: the header must start and end with ---")
    record: dict[str, Any] = {"sample": 1, "collection_error": None}
    for line in header.splitlines():
        field, _, value = line.partition(":")
        if field not in (*HEAD, *FIELDS):
            raise ValueError(f"{path}: unknown header line {field!r}")
        try:
            record[field] = json.loads(value)
        except json.JSONDecodeError:
            raise ValueError(f"{path}: {field} must be a JSON value, such as text in double quotes") from None
    missing = [field for field in REQUIRED if field not in record]
    if missing:
        raise ValueError(f"{path}: missing {', '.join(missing)}")
    urls = record["cited_urls"]
    if not isinstance(urls, list) or not all(isinstance(url, str) for url in urls):
        raise ValueError(f"{path}: cited_urls must be a list of links")
    record["raw_text"] = text.strip() or None
    if bool(record["raw_text"]) == bool(record["collection_error"]):
        raise ValueError(f"{path}: needs either an answer or a collection_error")
    return record
