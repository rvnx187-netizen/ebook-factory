"""Shared completeness checks for authored and provider-generated chapters."""

from __future__ import annotations

import re

MIN_CHAPTER_BODY_CHARACTERS = 120


def _normalize(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def has_substantive_content(
    content: str, title: str, sections: list[str], minimum_characters: int = MIN_CHAPTER_BODY_CHARACTERS
) -> bool:
    headings = {_normalize(title), *(_normalize(section) for section in sections)}
    paragraphs = [
        paragraph.strip()
        for paragraph in re.split(r"\n\s*\n", content or "")
        if paragraph.strip()
    ]
    body = [paragraph for paragraph in paragraphs if _normalize(paragraph) not in headings]
    return len(_normalize("\n\n".join(body))) >= minimum_characters
