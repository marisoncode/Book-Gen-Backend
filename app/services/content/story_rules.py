"""Story Book Rules (S1-S9) applied when content_type == 'story'."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.services.content.garbled_detector import detect_garbled_spans

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?।])\s+")


def _max_sentences_for_grade(grade: str) -> int:
    num_str = "".join(ch for ch in (grade or "") if ch.isdigit())
    g = int(num_str) if num_str else 2
    if g <= 2:
        return 3
    if g <= 4:
        return 4
    return 5


def split_story_beats(story_text: str, grade: str = "Grade 2") -> List[str]:
    """S1/S6: Split story text into ordered page-sized beats without altering sentences."""
    cleaned = (story_text or "").strip()
    if not cleaned:
        return []
    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]
    if not sentences:
        return []
    per_page = _max_sentences_for_grade(grade)
    beats: List[str] = []
    for i in range(0, len(sentences), per_page):
        beats.append(" ".join(sentences[i : i + per_page]))
    return beats


def map_story_structure(beats: List[str]) -> Dict[str, int]:
    """S3: Map beats to beginning, problem, turn, ending, moral (0-indexed beat indices)."""
    n = len(beats)
    if n == 0:
        return {}
    if n == 1:
        return {"beginning": 0, "problem": 0, "turn": 0, "ending": 0}
    if n == 2:
        return {"beginning": 0, "problem": 0, "turn": 1, "ending": 1}
    if n == 3:
        return {"beginning": 0, "problem": 1, "turn": 1, "ending": 2}
    return {
        "beginning": 0,
        "problem": max(1, n // 4),
        "turn": max(1, n // 2),
        "ending": n - 1,
    }


def build_wordless_illustration_prompt(
    beat_text: str,
    characters: List[Dict[str, str]],
) -> str:
    """S4/S5: Inject exact character bible descriptions for mentioned characters, wordless."""
    beat_low = (beat_text or "").lower()
    matched_descs: List[str] = []
    for ch in characters or []:
        name = str(ch.get("name", "")).strip()
        if not name:
            continue
        if name.lower() in beat_low:
            desc = ", ".join(
                str(ch.get(k, "")).strip()
                for k in ("species", "colors", "clothing", "size", "description")
                if str(ch.get(k, "")).strip()
            )
            matched_descs.append(f"{name} ({desc})" if desc else name)
    char_clause = f" Characters in scene: {'; '.join(matched_descs)}." if matched_descs else ""
    return (
        f"Wordless children's storybook illustration. "
        f"STRICTLY NO TEXT, NO WORDS, NO LETTERS, NO NUMBERS, NO LABELS inside the image."
        f"{char_clause} Scene: {beat_text[:220]}"
    )


def build_story_pages(
    stories: List[Dict[str, Any]],
    grade: str = "Grade 2",
    language: str = "English",
) -> Dict[str, Any]:
    """S1-S9: Build ordered pages for one or more stories in a single script."""
    all_pages: List[Dict[str, Any]] = []
    story_reports: List[Dict[str, Any]] = []
    pnum = 1

    for s_idx, story in enumerate(stories, start=1):
        title = str(story.get("title") or f"Story {s_idx}").strip()
        text = str(story.get("text") or "").strip()
        moral = str(story.get("moral") or "").strip()
        characters = list(story.get("characters") or [])
        vocab = list(story.get("vocabulary") or [])[:5]

        # S8: Check Indic/script corruption
        garbled = detect_garbled_spans(text)

        # S9: Each story starts on its own page with its own title, characters, and moral
        beats = split_story_beats(text, grade=grade)
        structure_map = map_story_structure(beats)

        start_page = pnum
        for b_idx, beat in enumerate(beats, start=1):
            all_pages.append(
                {
                    "page_number": pnum,
                    "story_index": s_idx,
                    "story_title": title,
                    "title": title if b_idx == 1 else f"{title} ({b_idx})",
                    "content_type": "story",
                    "components": ["story_beat", "illustration"],  # S2: No Key Words / DYK / moral here
                    "text": beat,
                    "language": language,
                    "illustration_prompt": build_wordless_illustration_prompt(beat, characters),
                    "needs_review": bool(garbled),
                }
            )
            pnum += 1

        # S7: Post-story pages (separate from story beats)
        all_pages.append(
            {
                "page_number": pnum,
                "story_index": s_idx,
                "story_title": title,
                "title": f"Think About It — {title}",
                "content_type": "story_activity",
                "components": ["think_about_it", "vocabulary"],
                "questions": [
                    "Who are the main characters in the story?",
                    "What problem happened?",
                    "Why did it happen?",
                    "How do you feel at the end?",
                ],
                "vocabulary": vocab,
            }
        )
        pnum += 1

        all_pages.append(
            {
                "page_number": pnum,
                "story_index": s_idx,
                "story_title": title,
                "title": f"Moral & Retell — {title}",
                "content_type": "story_moral",
                "components": ["moral", "retell_order"],
                "moral": moral,
                "retell_instruction": "Put the story pictures in the correct order (1, 2, 3...).",
                "beat_count": len(beats),
            }
        )
        pnum += 1

        story_reports.append(
            {
                "story_index": s_idx,
                "title": title,
                "start_page": start_page,
                "end_page": pnum - 1,
                "beat_count": len(beats),
                "structure_map": structure_map,
                "garbled_spans": garbled,
            }
        )

    return {"pages": all_pages, "stories": story_reports}
