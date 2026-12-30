from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import List
from pydantic import BaseModel, Field

from app.schemas.story_book import ParsedBookModel
from app.services.design.storybook_layout import StoryPageSpec

BAD_PLACEHOLDERS = [
    r"\[author",
    r"\[institute",
    r"\[year\]",
    r"early childhood values,\s*manners,\s*and foundational learning concepts",
    r"\blorem ipsum\b",
    r"\bTODO\b",
]


class QAReport(BaseModel):
    passed: bool = True
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)


def run_qa_checks(
    book: ParsedBookModel,
    specs: List[StoryPageSpec],
    expected_story_count: int = 0,
) -> QAReport:
    errors: List[str] = []
    warnings: List[str] = []

    if expected_story_count > 0 and len(book.stories) != expected_story_count:
        errors.append(
            f"Story count mismatch: script has {expected_story_count} stories, book has {len(book.stories)}."
        )

    seen_paras: List[str] = []
    for sp in specs:
        for p in sp.paragraphs:
            for pat in BAD_PLACEHOLDERS:
                if re.search(pat, p, re.IGNORECASE):
                    errors.append(f"Page {sp.page_index}: placeholder or filler text detected ('{p[:40]}...').")
            for prev in seen_paras:
                if SequenceMatcher(None, p.lower(), prev.lower()).ratio() > 0.9:
                    warnings.append(f"Page {sp.page_index}: near-duplicate paragraph ('{p[:40]}...').")
                    break
            seen_paras.append(p)

    return QAReport(passed=len(errors) == 0, errors=errors, warnings=warnings)
