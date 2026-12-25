"""Site-readiness checks: robots.txt, llms.txt, page metadata and template leaks.

Page content is untrusted: it is parsed as data and never executed or followed.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
import urllib.robotparser
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

from growth_harness.scoring.untrusted import injection_flags

AI_CRAWLERS = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "Claude-SearchBot",
    "PerplexityBot",
    "Google-Extended",
    "Googlebot",
    "Bingbot",
)
MAX_BYTES = 2_000_000

# Returns (status, body). Status 404 means the file does not exist.
Fetch = Callable[[str], tuple[int, str]]


def http_fetch(url: str, timeout: float = 15.0) -> tuple[int, str]:
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"refusing to fetch non-http URL: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": "growth-harness-site-check"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read(MAX_BYTES).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""


def check_robots(body: str | None) -> dict[str, Any]:
    if body is None:
        return {"present": False, "blocked": [], "sitemaps": []}
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(body.splitlines())
    return {
        "present": True,
        "blocked": [agent for agent in AI_CRAWLERS if not parser.can_fetch(agent, "/")],
        "sitemaps": parser.site_maps() or [],
    }


def check_llms_txt(body: str | None) -> dict[str, Any]:
    if body is None:
        return {"present": False, "issues": ["llms.txt missing"]}
    issues = []
    stripped = body.strip()
    if not stripped:
        issues.append("llms.txt is empty")
    elif stripped.startswith("<"):
        issues.append("llms.txt is HTML, not markdown")
    elif not stripped.startswith("# "):
        issues.append("llms.txt does not start with a '# ' title")
    return {"present": True, "issues": issues, "injection_flags": injection_flags(body)}


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.meta: dict[str, str] = {}
        self.canonical: str | None = None
        self.json_ld: list[str] = []
        self.text: list[str] = []
        self.comments: list[str] = []
        self._stack: list[str] = []
        self._ld = False
        self._svg = 0

    def handle_starttag(self, tag, attrs):
        attr = {key: value or "" for key, value in attrs}
        if tag == "meta":
            name = (attr.get("name") or attr.get("property") or "").lower()
            if name:
                self.meta[name] = attr.get("content", "")
        elif tag == "link" and "canonical" in attr.get("rel", "").lower():
            self.canonical = attr.get("href")
        elif tag == "svg":
            self._svg += 1
        elif tag in {"script", "style", "title"}:
            self._stack.append(tag)
            self._ld = tag == "script" and attr.get("type", "").lower() == "application/ld+json"

    def handle_endtag(self, tag):
        if self._stack and self._stack[-1] == tag:
            self._stack.pop()
            self._ld = False
        elif tag == "svg" and self._svg:
            self._svg -= 1

    def handle_comment(self, data):
        self.comments.append(data)

    def handle_data(self, data):
        current = self._stack[-1] if self._stack else None
        if current == "title":
            if not self._svg:
                self.title += data
        elif current == "script":
            if self._ld:
                self.json_ld.append(data)
        elif current != "style" and data.strip():
            self.text.append(data)


def check_page(html: str) -> dict[str, Any]:
    page = _Page()
    page.feed(html)
    visible = "\n".join(page.text)
    issues = []
    if not page.title.strip():
        issues.append("missing title")
    if not page.meta.get("description", "").strip():
        issues.append("missing meta description")
    if not page.canonical:
        issues.append("missing canonical link")
    if "noindex" in page.meta.get("robots", "").lower():
        issues.append("page is noindex")
    schema_types: list[str] = []
    for block in page.json_ld:
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            issues.append("invalid JSON-LD block")
            continue
        if isinstance(data, dict):
            data = data.get("@graph", [data])
        for node in data if isinstance(data, list) else []:
            if isinstance(node, dict) and node.get("@type"):
                schema_types.append(str(node["@type"]))
    if re.search(r"(^|\n)\s*---\s*\n\s*[A-Za-z_][\w-]*\s*:", visible):
        issues.append("front matter visible on page")
    if re.search(r"\{\{.*?\}\}|\{%.*?%\}", visible):
        issues.append("unrendered template tag visible on page")
    if re.search(r"\"@(context|type)\"\s*:", visible):
        issues.append("schema markup visible as page text")
    return {
        "title": page.title.strip(),
        "schema_types": schema_types,
        "issues": issues,
        "injection_flags": injection_flags("\n".join([visible, *page.comments, *page.meta.values()])),
    }


def check_site(base_url: str, fetch: Fetch, page_paths: tuple[str, ...] = ("/",)) -> dict[str, Any]:
    base = base_url.rstrip("/")

    def get(path: str) -> tuple[str | None, str | None]:
        try:
            status, body = fetch(base + path)
        except Exception as exc:  # report it; one dead URL must not end the check
            return None, f"{path}: {type(exc).__name__}: {exc}"
        if status == 404:
            return None, None
        if status >= 400:
            return None, f"{path}: HTTP {status}"
        return body, None

    errors: list[str] = []
    bodies: dict[str, str | None] = {}
    paths = ("/robots.txt", "/llms.txt", *page_paths)
    with ThreadPoolExecutor(max_workers=8) as pool:  # results come back in path order
        fetched = list(pool.map(get, paths))
    for path, (body, error) in zip(paths, fetched):
        bodies[path] = body
        if error:
            errors.append(error)
    return {
        "robots": check_robots(bodies["/robots.txt"]),
        "llms_txt": check_llms_txt(bodies["/llms.txt"]),
        "pages": {path: check_page(bodies[path]) for path in page_paths if bodies[path] is not None},
        "errors": errors,
    }


def check_directory(root: Path) -> dict[str, Any]:
    """Offline check of saved files: robots.txt, llms.txt and *.html under root."""

    def read(path: Path) -> str | None:
        return path.read_text("utf-8", "replace") if path.is_file() else None

    return {
        "robots": check_robots(read(root / "robots.txt")),
        "llms_txt": check_llms_txt(read(root / "llms.txt")),
        "pages": {str(p.relative_to(root)): check_page(read(p) or "") for p in sorted(root.rglob("*.html"))},
        "errors": [],
    }
