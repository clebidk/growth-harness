"""Text helpers for brand matching and prompt lint."""

from __future__ import annotations

import re
import unicodedata


def fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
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


def brand_names(brand: dict) -> list[str]:
    names = [brand["name"], *brand.get("aliases", [])]
    # Longest first so "Cedar & Steam" wins over shorter aliases.
    return sorted({name for name in names if name}, key=len, reverse=True)


def mentions_brand(text: str, brand: dict) -> bool:
    cleaned = strip_urls(text)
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
    folded_domains = [fold(domain).lstrip(".") for domain in domains]
    for url in urls:
        host = fold(url)
        if any(domain in host for domain in folded_domains):
            return True
    return False
