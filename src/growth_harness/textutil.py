"""Text helpers for brand matching and prompt lint."""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qs, urlsplit


def straighten(text: str) -> str:
    """Turn curly apostrophes straight, one character for one, so "don’t" matches "don't"."""
    return text.translate({0x2018: "'", 0x2019: "'", 0x02BC: "'"})


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", straighten(text))
    stripped = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return stripped.casefold()


def strip_urls(text: str) -> str:
    return re.sub(r"https?://\S+", " ", text)


def contains_phrase(text: str, phrase: str) -> bool:
    haystack = fold(strip_urls(text))
    needle = fold(phrase).strip()
    if not needle:
        return False
    pattern = r"(?<!\w)" + re.escape(needle) + r"(?!\w)"
    return re.search(pattern, haystack) is not None


def exact_name_pattern(name: str) -> str:
    return r"(?<!\w)" + re.escape(name) + r"(?!\w)"


def contains_exact_name(text: str, name: str) -> bool:
    """For a competitor whose name is an everyday word: "Relay" counts and "relay" doesn't."""
    return re.search(exact_name_pattern(name), strip_urls(text)) is not None


def brand_names(brand: dict) -> list[str]:
    names = [brand["name"], *brand.get("aliases", [])]
    # Longest first so "Cedar & Steam" wins over shorter aliases.
    return sorted({name for name in names if name}, key=len, reverse=True)


def _names_phrase_brand(text: str, name: str) -> bool:
    """For a name that is also ordinary words: exact capitals, and not "Saving Oregon's wetlands"."""
    return re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w|'s\b)", straighten(text)) is not None


def mentions_brand(text: str, brand: dict) -> bool:
    cleaned = strip_urls(text)
    if brand.get("name_is_common_phrase"):
        return any(_names_phrase_brand(cleaned, name) for name in brand_names(brand))
    if any(contains_phrase(cleaned, name) for name in brand_names(brand)):
        # Same-name company: if distinguishing terms dominate and brand phrase is absent
        # after removing confused names, still a mention of the phrase. Collision is
        # handled by the scorer using confused_with.
        return True
    return False


def mentions_confused_company(text: str, brand: dict) -> bool:
    for other in brand.get("confused_with", []):
        if contains_phrase(text, other["name"]):
            return True
        terms = other.get("distinguishing_terms") or []
        if terms and all(contains_phrase(text, term) for term in terms[:1]) and contains_phrase(
            text, other["name"].split()[0]
        ):
            # Weak signal only; the scorer uses explicit confused-with names.
            pass
    return False


def domain_cited(urls: list[str], domains: list[str]) -> bool:
    """True when a link's own host is one of the domains or a subdomain, not a look-alike."""
    wanted = [fold(domain).strip(".").removeprefix("www.") for domain in domains]
    hosts = [_host(url) for url in urls]
    return any(host == domain or host.endswith(f".{domain}") for host in hosts for domain in wanted)


def _host(url: str) -> str:
    address = url.strip()
    if "://" not in address:
        address = f"https://{address}"
    try:
        parts = urlsplit(address)
    except ValueError:
        return ""
    # Google wraps copied links as google.com/url?q=<the real link>.
    if re.fullmatch(r"(www\.)?google\.[a-z.]+", parts.netloc.casefold()) and parts.path == "/url":
        query = parse_qs(parts.query)
        target = (query.get("q") or query.get("url") or [""])[0]
        if target.startswith(("http://", "https://")):
            return _host(target)
    # Links found in prose can end in punctuation, such as "peaksaunas.example)."
    found = re.match(r"[a-z0-9.-]+", fold(parts.netloc.rpartition("@")[2]))
    return found.group().strip(".") if found else ""
