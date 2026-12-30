from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from app.schemas.story_book import (
    CharacterSpec,
    LayoutRule,
    ParsedBookModel,
    ParsedScriptBook,
    ProductionSpec,
    SceneModel,
    ScriptPageModel,
    StoryModel,
)

PLACEHOLDER_PATTERNS = [
    r"\[author[^\]]*\]",
    r"\[institute[^\]]*\]",
    r"\[year\]",
    r"\[address\]",
    r"\[city\]",
    r"\[pin\]",
    r"\[month[^\]]*\]",
    r"\[to be added\]",
    r"\[illustrator[^\]]*\]",
    r"\[designer[^\]]*\]",
    r"early childhood values,\s*manners,\s*and foundational learning concepts",
    r"\blorem ipsum\b",
    r"\bTODO\b",
]

UK_TO_US = {
    "colour": "color",
    "colours": "colors",
    "colourful": "colorful",
    "favourite": "favorite",
    "favourites": "favorites",
    "centred": "centered",
    "flavour": "flavor",
    "neighbour": "neighbor",
}
US_TO_UK = {v: k for k, v in UK_TO_US.items()}


def normalize_spelling(text: str, variant: str = "US") -> str:
    mapping = UK_TO_US if variant.upper() == "US" else US_TO_UK
    out = text
    for src, dst in mapping.items():
        out = re.sub(rf"\b{src}\b", dst, out)
        out = re.sub(rf"\b{src.capitalize()}\b", dst.capitalize(), out)
    return out


def sanitize_text(text: str, spelling: str = "US") -> str:
    if not text:
        return ""
    cleaned = text.strip()
    for pat in PLACEHOLDER_PATTERNS:
        cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(Tip|Note|Study Tip):\s*\1:\s*", r"\1: ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if cleaned.count('"') % 2 == 1:
        cleaned = cleaned.rstrip('"') + '"'
    return normalize_spelling(cleaned, variant=spelling)


def _parse_layout_note(note: str) -> LayoutRule:
    low = (note or "").lower()
    pos = "top" if "at the top" in low else ("center" if "centred" in low or "centered" in low else "bottom")
    full_bleed = "full-bleed" in low or "full bleed" in low
    title_banner = "decorative banner" in low
    m_lines = re.search(r"maximum\s+(\d+)\s+lines", low)
    max_lines = int(m_lines.group(1)) if m_lines else 4
    m_pt = re.search(r"(\d+)\s*pt", low)
    font_pt = int(m_pt.group(1)) if m_pt else 24
    return LayoutRule(
        text_position=pos,
        max_lines=max_lines,
        font_pt=font_pt,
        full_bleed=full_bleed,
        title_banner=title_banner,
    )


def parse_structured_50_page_script(raw_text: str) -> ParsedScriptBook:
    """
    Deterministic 1:1 parser for structured scripts with 'BOOK PAGE NN OF MM  <SECTION> | <role>' headers.
    Preserves STORY TEXT verbatim (normalizing only whitespace/quotes) and strips production-only fields.
    """
    text = (raw_text or "").strip()
    if not text:
        raise ValueError("Script text is empty.")
    # Strip PDF page-break markers like "--- Page 11 ---"
    text = re.sub(r"-{2,}\s*Page\s+\d+\s*-{2,}", "", text, flags=re.IGNORECASE)

    blocks = re.split(r"(?=BOOK\s+PAGE\s+\d+\s+OF\s+\d+)", text, flags=re.IGNORECASE)
    pages: List[ScriptPageModel] = []
    title = "Untitled Book"
    subtitle = ""
    age_group = "3-5"

    for blk in blocks:
        hdr = re.match(r"BOOK\s+PAGE\s+(\d+)\s+OF\s+(\d+)\s+([^\|\n]+)(?:\|\s*([^\n]+))?", blk, re.IGNORECASE)
        if not hdr:
            continue
        p_num = int(hdr.group(1))
        section = hdr.group(3).strip()
        role = (hdr.group(4) or "").strip()

        story_no: Optional[int] = None
        story_title = ""
        m_st = re.match(r"STORY\s+(\d+):\s*(.+)", section, re.IGNORECASE)
        if m_st:
            story_no = int(m_st.group(1))
            story_title = m_st.group(2).strip()

        if p_num == 1:
            lines = [ln.strip() for ln in blk.splitlines()[1:] if ln.strip()]
            if lines:
                title = lines[0]
            if len(lines) > 1:
                subtitle = lines[1]
            if "3 to 5" in blk or "3-5" in blk:
                age_group = "3-5"

        heading_m = re.search(r"(?:PAGE\s+HEADING|STORY\s+TITLE)\s*\n([^\n]+)", blk, re.IGNORECASE)
        heading = heading_m.group(1).strip() if heading_m else story_title

        theme_m = re.search(r"Theme:\s*([^\n]+)", blk, re.IGNORECASE)
        theme = theme_m.group(1).strip() if theme_m else ""

        # Extract STORY TEXT verbatim
        st_matches = re.findall(
            r"STORY\s+TEXT[^\n]*\n(.*?)(?=\n(?:RHYME\s+\d+\s+TITLE|ILLUSTRATION\s+BRIEF|CHARACTERS\s+ON\s+PAGE|LAYOUT\s+NOTE|LEARNING\s+POINT|END\s+MARK|BACK\s+COVER\s+BLURB|ABOUT\s+THE\s+PUBLISHER|$))",
            blk,
            re.IGNORECASE | re.DOTALL,
        )
        text_blocks = [re.sub(r"\s+", " ", m).strip() for m in st_matches if m.strip()]

        ib_m = re.search(
            r"(?:COVER\s+)?ILLUSTRATION\s+BRIEF\s*\n(.*?)(?=\n(?:CHARACTERS\s+ON\s+PAGE|LAYOUT\s+NOTE|PRODUCTION\s+SPECIFICATIONS|$))",
            blk,
            re.IGNORECASE | re.DOTALL,
        )
        illustration_brief = re.sub(r"\s+", " ", ib_m.group(1)).strip() if ib_m else ""

        ch_m = re.search(
            r"CHARACTERS\s+ON\s+PAGE\s*\n(.*?)(?=\n(?:LAYOUT\s+NOTE|LEARNING\s+POINT|END\s+MARK|$))",
            blk,
            re.IGNORECASE | re.DOTALL,
        )
        characters = [c.strip() for c in (ch_m.group(1).split(",") if ch_m else []) if c.strip()]

        ln_m = re.search(r"LAYOUT\s+NOTE\s*\n(.*?)(?=\n(?:LEARNING\s+POINT|END\s+MARK|$))", blk, re.IGNORECASE | re.DOTALL)
        layout = _parse_layout_note(ln_m.group(1) if ln_m else "")

        lp_m = re.search(r"LEARNING\s+POINT[^\n]*\n(.*?)(?=\n(?:END\s+MARK|$))", blk, re.IGNORECASE | re.DOTALL)
        learning_point = re.sub(r"\s+", " ", lp_m.group(1)).strip() if lp_m else ""

        em_m = re.search(r"END\s+MARK\s*\n(.*?)$", blk, re.IGNORECASE | re.DOTALL)
        end_mark = re.sub(r"\s+", " ", em_m.group(1)).strip() if em_m else ""

        pages.append(
            ScriptPageModel(
                number=p_num,
                section=section,
                role=role,
                story_no=story_no,
                story_title=story_title,
                theme=theme,
                heading=heading,
                text_blocks=text_blocks,
                illustration_brief=illustration_brief,
                characters=characters,
                layout=layout,
                learning_point=learning_point,
                end_mark=end_mark,
            )
        )

    if not pages:
        raise ValueError("No 'BOOK PAGE NN OF MM' pages found in script.")

    return ParsedScriptBook(
        title=title,
        subtitle=subtitle,
        age_group=age_group,
        production_spec=ProductionSpec(),
        pages=pages,
    )


def parse_script_to_book(
    raw_text: str,
    age_group: str = "6-8",
    author: str = "",
    spelling: str = "US",
) -> ParsedBookModel:
    """Compatibility wrapper returning ParsedBookModel from structured story scripts."""
    parsed = parse_structured_50_page_script(raw_text)
    stories_map: Dict[int, StoryModel] = {}
    characters: List[CharacterSpec] = []
    seen_chars = set()

    for p in parsed.pages:
        for c in p.characters:
            if c not in seen_chars:
                seen_chars.add(c)
                characters.append(CharacterSpec(name=c))
        if p.story_no is not None:
            if p.story_no not in stories_map:
                stories_map[p.story_no] = StoryModel(
                    number=p.story_no, title=p.story_title, theme=p.theme, scenes=[], lesson=""
                )
            if p.text_blocks:
                stories_map[p.story_no].scenes.append(
                    SceneModel(
                        scene_number=len(stories_map[p.story_no].scenes) + 1,
                        paragraphs=p.text_blocks,
                        image_prompt=p.illustration_brief,
                        characters_present=p.characters,
                    )
                )
            if p.learning_point:
                stories_map[p.story_no].lesson = p.learning_point

    return ParsedBookModel(
        title=parsed.title,
        subtitle=parsed.subtitle,
        author=sanitize_text(author, spelling=spelling),
        age_group=parsed.age_group or age_group,
        characters=characters,
        stories=[stories_map[k] for k in sorted(stories_map.keys())],
    )


def sanitize_and_validate_book(book: ParsedBookModel, spelling: str = "US") -> Tuple[ParsedBookModel, List[str]]:
    warnings: List[str] = []
    seen_paras: List[str] = []
    for story in book.stories:
        story.title = sanitize_text(story.title, spelling=spelling)
        story.lesson = sanitize_text(story.lesson, spelling=spelling)
        for scene in story.scenes:
            cleaned_paras = []
            for p in scene.paragraphs:
                cp = sanitize_text(p, spelling=spelling)
                for prev in seen_paras:
                    if SequenceMatcher(None, cp.lower(), prev.lower()).ratio() > 0.9:
                        warnings.append(f"Near-duplicate paragraph in Story {story.number}: '{cp[:50]}...'")
                        break
                seen_paras.append(cp)
                cleaned_paras.append(cp)
            scene.paragraphs = cleaned_paras
    return book, warnings
