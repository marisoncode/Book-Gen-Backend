import re
from typing import List

from app.schemas.book import (
    VALID_PAGE_LAYOUTS,
    BookBible,
    BookOutline,
    BookProject,
    InputMode,
    OutlinePageSpec,
    PageType,
    SourceAnalysis,
    StructuredContentBlock,
    utc_now_iso,
)
from app.services.ai.local_provider import extract_keywords
from app.services.ai.manager import ai_service
from app.services.design.border_generator import available_content_size_mm
from app.services.design.themes import get_subject_meta


def _to_str_list(items: object, limit: int = 10) -> List[str]:
    if not isinstance(items, list):
        return []
    out: List[str] = []
    for item in items[:limit]:
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, dict):
            name = item.get("name") or item.get("title") or item.get("question") or item.get("text") or item.get("term") or ""
            desc = item.get("description") or item.get("role") or item.get("instruction") or ""
            combined = f"{name}: {desc}".strip(": ") if (name or desc) else str(item)
            out.append(combined)
        else:
            out.append(str(item))
    return out


_HEADING_PREFIX_RE = re.compile(
    r"^(?:#{1,4}\s+|(?:story|chapter|lesson|topic|unit|module|part|fable|tale)\s*\d*\s*[:.\-]\s*)",
    re.IGNORECASE,
)


def _is_standalone_heading(block: str) -> bool:
    """Detects short standalone title lines in user scripts (e.g. 'The Honest Woodcutter')."""
    if "\n" in block:
        return False
    s = block.strip()
    if not s or len(s) > 85:
        return False
    if "|" in s or any(sym in s for sym in ("=", "×", "÷", "√", "^")):
        return False
    if re.search(r"\d+\s*[+\-−*/]\s*\d+", s):
        return False
    if s.startswith("#"):
        return True
    words = s.split()
    if len(words) > 10:
        return False
    if s[-1] in ".!?,;":
        return False
    if _HEADING_PREFIX_RE.match(s):
        return True
    # Title-like standalone phrase (must start with an uppercase letter)
    return s[0].isupper()


def _clean_section_label(raw: str) -> str:
    """Strips internal script-reference markers ('Part 1:', 'Page 3 –', '(Story)', 'Reading Page —') from student-facing labels."""
    s = (raw or "").strip()
    s = re.sub(r"^(?:PAGE|PART|SECTION|MODULE)\s+\d+\s*[–—\-:]\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^Reading\s+Page\s*[–—\-:]\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\((?:story|worksheet|activity|dialogue|prompting|notes?|ref(?:erence)?)\)\s*$", "", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip(" –—-:")


_ANSWER_KEY_MARKER_RE = re.compile(
    r"(?:^|\n)\s*(?:#{1,4}\s*)?(?:\*{0,2})\s*(?:answer\s*key(?:\s*\([^)]*\))?|answers?\s*\(\s*for\s+(?:the\s+)?teachers?\s*\)|teacher'?s?\s+answer\s*key|solutions?\s*\(\s*for\s+(?:the\s+)?teachers?\s*\))\s*:?\s*(?:\*{0,2})\s*(?:\n|$)",
    re.IGNORECASE,
)


def _strip_teacher_answer_key(text: str) -> str:
    """Removes any Teacher Answer Key / Teacher's Notes block so teacher-only text never leaks onto student pages."""
    if not text:
        return ""
    m = _ANSWER_KEY_MARKER_RE.search(text)
    cleaned = text[: m.start()].rstrip(" \r\n-") if m else text
    # Strip inline 'Teacher's note(s)...' sections up to the next Part/Exercise/Scene/Activity/Check yourself heading
    cleaned = re.sub(
        r"(?:^|\n)\s*(?:#{1,4}\s*)?teacher'?s?\s+notes?(?:\s+on\s+[^\n:]{2,50})?\s*:?\s*\n(?:(?!\n\s*(?:part\s*\d|chapter\s*\d|page\s*\d|exercise\s*\d|scene\s*\d|activity\s*\d|check\s+yourself|challenge\s*\d|project\b|reflect\b)).)*",
        "\n",
        cleaned,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return cleaned.strip()


_SUBHEADING_DETECT_RE = re.compile(
    r"(?:^|\n)\s*(?:(?:#{1,4}\s+))?((?:Scene\s+\d+|Activity\s+\d+|Exercise\s+\d+|Challenge\s+\d+|"
    r"Play-way\s+Activity|Wow\s+Activity|Music\s+Activity|Art\s+Activity|Bring\s+from\s+Home(?:\s+Activity)?|"
    r"Connect\s+with\s+[A-Za-z &]+|Subject\s+link\s*\([^)]+\)|TED\s+Talk(?:\s*\([^)]+\))?|"
    r"Mental\s+Maths|Check\s+yourself|Comparing\s+Numbers|Let\s+us\s+find\s+out)"
    r"(?:\s*[:\-–—]\s*[^\n]{2,60})?)",
    re.IGNORECASE,
)


def _extract_slice_subheading(excerpt: str, chapter: str, part_idx: int) -> str:
    """Picks a real, descriptive student-facing subheading from a slice instead of repeating 'Chapter — Part N of M'."""
    m = _SUBHEADING_DETECT_RE.search(excerpt or "")
    if m:
        cand = re.sub(r"\s+", " ", m.group(1)).strip(" :–—-.")
        # Clean redundant prefixes like "Scene 4: " only when descriptive subtitle follows
        if ":" in cand:
            prefix, rest = cand.split(":", 1)
            if len(rest.strip()) >= 5 and re.match(r"^(?:scene|activity|exercise|challenge)\s+\d+$", prefix.strip(), re.IGNORECASE):
                cand = f"{prefix.strip()}: {rest.strip()}" if "exercise" in prefix.lower() or "challenge" in prefix.lower() else rest.strip()
        return cand[:70]
    return chapter


def split_script_sections(script_text: str) -> List[dict]:
    """
    Splits a multi-story or multi-chapter script into sequential sections:
      [{"story_id": "story_1", "title": "...", "text": "..."}, ...]
    If the manuscript uses explicit `# PAGE N – ...` / `# CHAPTER ...` headers,
    ONLY those top-level markers create section boundaries (skipping Cover/Index).
    """
    cleaned = _strip_teacher_answer_key(
        re.sub(r"^\[[^\]]+\]\s*", "", (script_text or ""), flags=re.MULTILINE).strip()
    )
    if not cleaned:
        return []

    # Fast-path: explicit `PAGE N – ...` / `CHAPTER N ...` / `PART N: ...` manuscript structure (with or without `#`, tolerant of missing space after keyword)
    page_heading_re = re.compile(
        r"^(?:#{1,3}\s+)?(PAGE\s*\d+\s*[–—\-:]\s*.+|CHAPTER\s*\d+\s*[–—\-:]?\s*.+|PART\s*\d+\s*[–—\-:]\s*.+)$",
        re.MULTILINE | re.IGNORECASE,
    )
    matches = list(page_heading_re.finditer(cleaned))
    if len(matches) >= 2:
        sections: List[dict] = []
        # Preserve substantial opening content before the first PART/CHAPTER/PAGE heading (e.g., Curiosity / Readiness)
        preamble = re.sub(r"^\s*-{3,}\s*$", "\n", cleaned[: matches[0].start()], flags=re.MULTILINE).strip()
        if len(preamble.split()) >= 40:
            # Prefer a clear section heading inside preamble if present (e.g. 'Curiosity: What do I already know?')
            pre_match = re.search(
                r"(?:^|\n)\s*(Curiosity\s*[:\-–—]\s*[^\n]{4,70}|Readiness\s*[:\-–—]?\s*[^\n]{0,60}|Warm[- ]?up\s*[:\-–—]?\s*[^\n]{0,60})",
                preamble,
                re.IGNORECASE,
            )
            pre_title = _clean_section_label(pre_match.group(1)) if pre_match else "Getting Started"
            pre_body = preamble[pre_match.end():].strip() if pre_match else preamble
            if len(pre_body.split()) >= 25:
                sections.append(
                    {
                        "story_id": "story_1",
                        "title": pre_title or "Getting Started",
                        "text": pre_body,
                    }
                )
        for i, m in enumerate(matches):
            raw_title = m.group(1).strip()
            # Skip front-matter cover/index pages — the renderer builds Cover & TOC automatically
            if re.search(r"\b(cover page|index|table of contents)\b", raw_title, re.IGNORECASE):
                continue
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(cleaned)
            body = re.sub(r"^\s*-{3,}\s*$", "\n", cleaned[start:end], flags=re.MULTILINE).strip()
            if not body:
                continue
            clean_title = _clean_section_label(raw_title) or raw_title
            sections.append(
                {
                    "story_id": f"story_{len(sections) + 1}",
                    "title": clean_title,
                    "text": body,
                }
            )
        if sections:
            return sections

    raw_blocks = [b.strip() for b in re.split(r"\r?\n\s*\r?\n", cleaned) if b.strip()]
    if len(raw_blocks) < 2:
        return []

    sections = []
    cur_title: str = ""
    cur_paras: List[str] = []
    ignore_short = {"and", "or", "example", "examples", "another example", "it contains", "therefore", "note", "remember", "answers", "practice time"}

    for idx, blk in enumerate(raw_blocks):
        blk_norm = blk.strip().rstrip(":").lower()
        has_next_body = idx + 1 < len(raw_blocks) and not _is_standalone_heading(raw_blocks[idx + 1])
        is_explicit = blk.startswith("#") or bool(_HEADING_PREFIX_RE.match(blk))
        if blk_norm not in ignore_short and _is_standalone_heading(blk) and (is_explicit or has_next_body):
            if cur_title and cur_paras:
                sections.append(
                    {
                        "story_id": f"story_{len(sections) + 1}",
                        "title": cur_title,
                        "text": "\n\n".join(cur_paras),
                    }
                )
            elif cur_paras and not cur_title:
                sections.append(
                    {
                        "story_id": f"story_{len(sections) + 1}",
                        "title": "Introduction",
                        "text": "\n\n".join(cur_paras),
                    }
                )
            cur_title = _HEADING_PREFIX_RE.sub("", blk).strip().rstrip(":")
            cur_paras = []
        else:
            cur_paras.append(blk)

    if cur_title and cur_paras:
        sections.append(
            {
                "story_id": f"story_{len(sections) + 1}",
                "title": cur_title,
                "text": "\n\n".join(cur_paras),
            }
        )

    return sections if len(sections) >= 2 else []


def _split_section_for_pages(section_text: str, count: int) -> List[str]:
    """Splits a section's paragraphs sequentially across `count` pages without mixing other sections."""
    if count <= 1:
        return [section_text.strip()]
    paras = [p.strip() for p in re.split(r"\r?\n\s*\r?\n", section_text or "") if p.strip()]
    if len(paras) >= count:
        chunks: List[str] = []
        total = len(paras)
        for i in range(count):
            start = (i * total) // count
            end = ((i + 1) * total) // count
            chunks.append("\n\n".join(paras[start:end]))
        return chunks

    # Fewer paragraphs than allocated pages: split sentences sequentially
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", section_text.strip()) if s.strip()]
    if len(sentences) >= count:
        chunks = []
        total_s = len(sentences)
        for i in range(count):
            start = (i * total_s) // count
            end = ((i + 1) * total_s) // count
            chunks.append(" ".join(sentences[start:end]))
        return chunks
    return [section_text.strip() for _ in range(count)]


def _count_distinct_exercise_blocks(text: str) -> int:
    """Counts distinct Exercise/Activity/Scene/Challenge/Mental Maths blocks in a section."""
    matches = re.findall(
        r"(?:^|\n)\s*(?:exercise|activity|scene|challenge|task|worksheet|drill)\s*\d+\b|(?:^|\n)\s*(?:mental\s+maths|wow\s+activity)\b",
        text or "",
        re.IGNORECASE,
    )
    return len({re.sub(r"\s+", " ", m.lower().strip()) for m in matches})


def _allocate_pages_across_sections(sections: List[dict], middle_slots: int) -> List[dict]:
    """Allocates `middle_slots` sequential pages across detected script sections proportionally."""
    k = len(sections)
    if k == 0 or middle_slots <= 0:
        return []
    weights = [
        max(1, len(s["text"].split()) + _count_distinct_exercise_blocks(s["text"]) * 55)
        for s in sections
    ]
    total_w = sum(weights)

    if middle_slots < k:
        # More sections than available slots: merge/group sequentially into first middle_slots slots
        counts = [1 if i < middle_slots else 0 for i in range(k)]
    else:
        counts = [max(1, int(round(middle_slots * (w / total_w)))) for w in weights]
        while sum(counts) > middle_slots:
            idx_max = max(range(k), key=lambda i: (counts[i], weights[i]))
            if counts[idx_max] > 1:
                counts[idx_max] -= 1
            else:
                break
        while sum(counts) < middle_slots:
            idx_min = max(range(k), key=lambda i: (weights[i] / counts[i]))
            counts[idx_min] += 1

    allocated: List[dict] = []
    for sec, cnt in zip(sections, counts):
        if cnt <= 0:
            continue
        slices = _split_section_for_pages(sec["text"], cnt)
        used_titles: set[str] = set()
        for part_idx, excerpt in enumerate(slices, start=1):
            sub_t = _extract_slice_subheading(excerpt, sec["title"], part_idx) if cnt > 1 else sec["title"]
            # Avoid exact duplicate titles across consecutive pages of the same section
            if sub_t.lower() in used_titles:
                alt = next(
                    (
                        ln.strip(" •-*–—:")
                        for ln in excerpt.splitlines()
                        if 8 <= len(ln.strip()) <= 48
                        and "---" not in ln
                        and not re.search(r"\bpage\s+\d+\b", ln, re.IGNORECASE)
                        and ln.strip()[-1] not in ".!?,;:"
                        and len(ln.strip().split()) <= 8
                        and ln.strip()[0].isupper()
                        and ln.strip().lower() not in used_titles
                    ),
                    "",
                )
                sub_t = alt[:60] if alt else sec["title"]
            used_titles.add(sub_t.lower())
            allocated.append(
                {
                    "story_id": sec["story_id"],
                    "chapter": sec["title"],
                    "title": sub_t,
                    "part_index": part_idx,
                    "part_total": cnt,
                    "source_excerpt": excerpt or sec["text"],
                    "full_section_text": sec["text"],
                }
            )
    return allocated


_MATH_LINE_RE = re.compile(r"(?:\d+\s*[+\-−×÷*/=]\s*\d+|[a-zA-Z]\s*=\s*[\w\s+\-*/().]+|\b\d+/\d+\b)")


def is_user_content_mode(book: BookProject) -> bool:
    """True when the user supplied educational content (Mode A), False for Prompt-Based Mode B."""
    if book.input_mode in (InputMode.SCRIPT, InputMode.PASTED, InputMode.UPLOAD, InputMode.MULTI_UPLOAD):
        return True
    if len((book.script_text or "").strip().split()) >= 25 or bool(getattr(book, "sources", [])):
        return True
    return False


def parse_source_to_structured_blocks(
    combined_text: str,
    subject: str = "",
) -> tuple[List[StructuredContentBlock], List[str]]:
    """
    Converts raw uploaded/pasted text into typed StructuredContentBlocks preserving
    all original text verbatim, while flagging potential inconsistencies in `validation_flags`.
    """
    cleaned = re.sub(r"^\[[^\]]+\]\s*", "", (combined_text or ""), flags=re.MULTILINE).strip()
    if not cleaned:
        return [], []

    raw_blocks = [b.strip() for b in re.split(r"\r?\n\s*\r?\n", cleaned) if b.strip()]
    blocks: List[StructuredContentBlock] = []
    flags: List[str] = []
    cur_chapter = "Chapter 1"
    sub_low = (subject or "").lower()

    for idx, blk in enumerate(raw_blocks):
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        b_id = f"sb_{idx + 1:03d}"
        b_type = "paragraph"
        req_ill = False
        placement = "top"
        hint = ""

        if _is_standalone_heading(blk):
            heading_txt = _HEADING_PREFIX_RE.sub("", blk).strip().rstrip(":")
            if blk.startswith("###"):
                b_type = "subheading"
            else:
                b_type = "chapter" if re.match(r"^(?:chapter|story|unit|lesson)\b", blk, re.IGNORECASE) or idx == 0 else "heading"
                cur_chapter = heading_txt or cur_chapter
        elif all("|" in ln for ln in lines) and len(lines) >= 2:
            b_type = "table"
        elif any(re.match(r"^(?:Q\s*\d*[.:)]?|Question\s*\d*[.:)]?|\d+[.)])\s+", ln, re.IGNORECASE) for ln in lines) and (
            "?" in blk or any(re.match(r"^(?:Ans|Answer)\s*[:.]", ln, re.IGNORECASE) for ln in lines)
        ):
            b_type = "qa_pair"
        elif all(re.match(r"^[-*•]\s+", ln) for ln in lines):
            b_type = "bullet_list"
        elif all(re.match(r"^\d+[.)]\s+", ln) for ln in lines):
            b_type = "numbered_list"
        elif len(lines) == 1 and ":" in lines[0] and 2 <= len(lines[0].split(":")[0].split()) <= 5 and len(lines[0]) <= 160:
            b_type = "definition"
        elif _MATH_LINE_RE.search(blk) and len(blk.splitlines()) <= 4:
            b_type = "math"
            # Flag unbalanced parentheses in math expressions instead of altering them
            if blk.count("(") != blk.count(")"):
                flags.append(f"Unbalanced parentheses in math expression: '{blk[:60]}'.")
        elif any(k in blk.lower() for k in ("activity:", "exercise:", "try it:", "practice:")):
            b_type = "activity"

        low_blk = blk.lower()
        is_exercise_or_math = any(
            k in low_blk for k in ("exercise", "practice", "solve", "fill in", "tick", "match", "compare", "skip count", "number line", "hundred chart", "true or false", "answer")
        ) or bool(_MATH_LINE_RE.search(blk))
        if b_type in ("paragraph", "chapter") and not is_exercise_or_math and (
            any(k in low_blk for k in ("diagram", "lifecycle", "cycle", "scene", "story", "forest", "pond", "market", "fair", "garden", "river", "planet", "cell", "circuit", "map"))
            or (b_type == "paragraph" and len(blk.split()) >= 55)
        ):
            req_ill = True
            hint = f"Wordless children's scene illustration for {cur_chapter}: {blk[:120]}"
            placement = "left" if (idx % 2 == 0) else "top"

        blocks.append(
            StructuredContentBlock(
                block_id=b_id,
                block_type=b_type,
                original_text=blk,
                order_index=idx,
                chapter_title=cur_chapter,
                requires_illustration=req_ill,
                illustration_hint=hint,
                illustration_placement=placement,
                metadata={"word_count": len(blk.split())},
            )
        )
    return blocks, flags


def select_preferred_layout(
    page_type: PageType,
    *,
    word_count: int = 0,
    paragraph_count: int = 0,
    illustration_count: int = 0,
    image_aspect_ratio: float = 1.33,
    activity_item_count: int = 0,
    avail_height_mm: float = 230.0,
    ai_choice: str | None = None,
) -> str:
    """
    Intelligently chooses one of the 4 CSS Grid/Flexbox layouts:
      - hero_top: 2-row grid (large upper visual + lower text)
      - split_2col: 2-column grid (text beside visual)
      - text_focus: single-column balanced vertical flow
      - activity_grid: 2-column card-based exercise grid
    """
    choice = (ai_choice or "").strip().lower()
    if page_type in (
        PageType.MCQ,
        PageType.QUIZ,
        PageType.ASSESSMENT,
        PageType.MATCHING,
        PageType.FILL_BLANKS,
        PageType.TRUE_FALSE,
        PageType.WORD_SEARCH,
        PageType.PUZZLE,
        PageType.LABEL_DIAGRAM,
    ) or activity_item_count >= 2:
        return "activity_grid"

    if page_type in (PageType.COLORING, PageType.DRAWING, PageType.SCIENTIFIC_DIAGRAM, PageType.PROCESS_DIAGRAM):
        return "hero_top"

    if page_type in (PageType.COVER, PageType.TABLE_OF_CONTENTS, PageType.REVISION, PageType.ANSWER_KEY, PageType.BACK_COVER):
        return "text_focus"

    if illustration_count <= 0:
        return "text_focus"

    # Estimate whether text + top hero fits comfortably inside border-adjusted vertical height
    estimated_text_mm = (max(1, word_count) / 14.0) * 6.0 + max(0, paragraph_count - 1) * 3.5
    hero_fits_vertically = (estimated_text_mm + 85.0) <= avail_height_mm

    if page_type in (PageType.STORY, PageType.EXPLANATION, PageType.INTRODUCTION, PageType.OBSERVATION):
        # Honor AI choice when it matches the physical constraints
        if choice in VALID_PAGE_LAYOUTS and choice != "activity_grid":
            if choice == "hero_top" and hero_fits_vertically:
                return "hero_top"
            if choice == "split_2col" and word_count <= 260:
                return "split_2col"
            if choice == "text_focus" and word_count >= 180:
                return "text_focus"

        # Wide landscape images or short visual-focused content work best in hero_top
        if (word_count <= 115 or paragraph_count <= 2 or image_aspect_ratio >= 1.45) and hero_fits_vertically:
            return "hero_top"
        # Medium-length content pairs cleanly side-by-side
        if word_count <= 245 and paragraph_count <= 4:
            return "split_2col"
        return "text_focus"

    return choice if choice in VALID_PAGE_LAYOUTS else ("split_2col" if illustration_count > 0 else "text_focus")


async def analyze_book_source(book: BookProject, combined_text: str) -> SourceAnalysis:
    detected_sections = split_script_sections(combined_text)
    section_names = [s["title"] for s in detected_sections]
    structured_blocks, val_flags = parse_source_to_structured_blocks(combined_text, subject=book.config.subject)
    sub_meta = get_subject_meta(book.config.subject)
    section_hint = (
        f"\nDetected sequential script sections/stories (preserve these exact titles in chronological order as subtopics): {section_names}\n"
        if section_names
        else ""
    )
    system_prompt = (
        "You are an expert educational curriculum designer. Analyze the provided source "
        "material for an educational book and return a JSON object with keys: "
        "suggested_title (concise book title extracted from content), "
        "suggested_subtitle (short subtitle), "
        "suggested_subject (academic subject), "
        "suggested_author (author/publisher if mentioned, else 'MI WAY Studio'), "
        "main_topic, learning_objectives (list of strings), important_facts (list), "
        "subtopics (list of sequential stories/chapters/units in narrative order — NEVER literary analysis headings like 'Character analysis' or 'Symbolism'), "
        "key_concepts (list), characters (list), "
        "vocabulary (list of {term, definition}), existing_questions (list), "
        "required_illustrations (list), required_diagrams (list), references (list), "
        "must_preserve_content (list), summary (string)."
    )
    user_prompt = (
        f"Book Title: {book.config.title}\n"
        f"Subject: {book.config.subject} (Diagram/Illustration focus: {sub_meta['diagram_focus']})\n"
        f"Grade: {book.config.grade} | Age Group: {book.config.age_group} | Language: {book.config.language}\n"
        f"{section_hint}\n"
        f"Source Material:\n{combined_text[:12000]}"
    )

    ai_json, provider_used = await ai_service.generate_json_with_fallback(
        user_prompt,
        system_prompt=system_prompt,
        preferred=book.config.ai_provider,
        book_id=book.book_id,
    )

    if isinstance(ai_json, list) and ai_json and isinstance(ai_json[0], dict):
        ai_json = ai_json[0]

    if ai_json and isinstance(ai_json, dict) and ai_json.get("main_topic"):
        # Populate book title/subtitle/subject/author from script/document if not explicitly set
        if not book.config.title or book.config.title == "Auto-Extracted Book":
            if ai_json.get("suggested_title"):
                book.config.title = str(ai_json["suggested_title"])[:180]
            else:
                book.config.title = str(ai_json.get("main_topic", "Educational Workbook"))[:180]
        if not book.config.subtitle and ai_json.get("suggested_subtitle"):
            sub_clean = re.sub(r"\s*[—–\-]\s*rewritten\s+in\b.*$", "", str(ai_json["suggested_subtitle"]), flags=re.IGNORECASE)
            sub_clean = re.sub(r"\s*\(\s*(?:class|grade)\s*\d+\s*\)\s*$", "", sub_clean, flags=re.IGNORECASE).strip()
            book.config.subtitle = sub_clean[:180]
        if (not book.config.subject or book.config.subject == "General Education") and ai_json.get("suggested_subject"):
            book.config.subject = str(ai_json["suggested_subject"])[:120]
        if book.config.author in ("", "AI Educational Book Studio") and ai_json.get("suggested_author"):
            book.config.author = str(ai_json["suggested_author"])[:120]
            book.config.publisher = book.config.author

        vocab_raw = ai_json.get("vocabulary", [])
        vocab_clean = []
        if isinstance(vocab_raw, list):
            for v in vocab_raw[:10]:
                if isinstance(v, dict):
                    vocab_clean.append(
                        {"term": str(v.get("term", v.get("word", ""))), "definition": str(v.get("definition", v.get("meaning", "")))}
                    )
                elif isinstance(v, str):
                    vocab_clean.append({"term": v, "definition": ""})
        subtopics = section_names if section_names else _to_str_list(ai_json.get("subtopics"), 10)
        analysis = SourceAnalysis(
            main_topic=str(ai_json.get("main_topic", book.config.topic or book.config.title)),
            learning_objectives=_to_str_list(ai_json.get("learning_objectives"), 8),
            important_facts=_to_str_list(ai_json.get("important_facts"), 10),
            subtopics=subtopics,
            key_concepts=_to_str_list(ai_json.get("key_concepts"), 10),
            characters=_to_str_list(ai_json.get("characters"), 6),
            vocabulary=vocab_clean,
            existing_questions=_to_str_list(ai_json.get("existing_questions"), 10),
            required_illustrations=_to_str_list(ai_json.get("required_illustrations"), 8),
            required_diagrams=_to_str_list(ai_json.get("required_diagrams"), 6),
            references=_to_str_list(ai_json.get("references"), 6),
            must_preserve_content=_to_str_list(ai_json.get("must_preserve_content"), 10),
            structured_blocks=structured_blocks,
            validation_flags=val_flags,
            summary=str(ai_json.get("summary", "")),
            provider_used=provider_used,
            analyzed_at=utc_now_iso(),
        )
        analysis.book_bible = await generate_book_bible(book, analysis)
        return analysis

    local_analysis = _local_analyze(book, combined_text)
    local_analysis.structured_blocks = structured_blocks
    local_analysis.validation_flags = val_flags
    local_analysis.book_bible = _build_local_book_bible(book, local_analysis)
    return local_analysis


def _build_local_book_bible(book: BookProject, analysis: SourceAnalysis) -> BookBible:
    vocab_terms = [
        v.get("term", "") for v in (analysis.vocabulary or []) if isinstance(v, dict) and v.get("term")
    ] or list(analysis.key_concepts[:8])
    chars = []
    for ch in (analysis.characters or [])[:4]:
        if ":" in ch:
            n, d = ch.split(":", 1)
            chars.append({"name": n.strip(), "description": d.strip()})
        else:
            chars.append({"name": ch.strip(), "description": f"Recurring friendly guide in {book.config.title}"})
    style = book.config.illustration_style or "Warm flat vector storybook art"
    return BookBible(
        tone=f"Warm, encouraging, kid-friendly voice for {book.config.grade} ({book.config.age_group})",
        reading_level=f"{book.config.grade} / ages {book.config.age_group} ({book.config.language})",
        vocabulary_list=vocab_terms[:12],
        characters=chars,
        illustration_style_prefix=(
            f"{style}, consistent character design, soft natural colors, "
            f"clean children's educational book artwork for ages {book.config.age_group}"
        ),
    )


async def generate_book_bible(book: BookProject, analysis: SourceAnalysis) -> BookBible:
    """Generates a consistent BookBible (tone, reading level, vocabulary, characters, illustration prefix)."""
    prompt = (
        f"Book Title: {book.config.title}\nSubject: {book.config.subject}\n"
        f"Grade: {book.config.grade} | Age Group: {book.config.age_group} | Language: {book.config.language}\n"
        f"Topic: {analysis.main_topic}\nCharacters: {analysis.characters}\n"
        f"Vocabulary: {analysis.vocabulary}\nIllustration Style: {book.config.illustration_style}\n\n"
        "Return JSON with keys: tone (str), reading_level (str), vocabulary_list (list of str), "
        "characters (list of {name, description}), illustration_style_prefix (str)."
    )
    ai_json, _ = await ai_service.generate_json_with_fallback(
        prompt,
        system_prompt="You are a children's book series editor creating a style & continuity bible. Return valid JSON.",
        preferred=book.config.ai_provider,
        book_id=book.book_id,
    )
    if isinstance(ai_json, dict) and ai_json.get("tone"):
        try:
            return BookBible(
                tone=str(ai_json.get("tone", "")),
                reading_level=str(ai_json.get("reading_level", f"{book.config.grade} ({book.config.age_group})")),
                vocabulary_list=[str(x) for x in (ai_json.get("vocabulary_list") or [])[:15]],
                characters=[
                    {"name": str(c.get("name", "")), "description": str(c.get("description", ""))}
                    for c in (ai_json.get("characters") or [])[:6]
                    if isinstance(c, dict)
                ],
                illustration_style_prefix=str(ai_json.get("illustration_style_prefix", book.config.illustration_style)),
            )
        except Exception:
            pass
    return _build_local_book_bible(book, analysis)


def _local_analyze(book: BookProject, combined_text: str) -> SourceAnalysis:
    combined_text = re.sub(r"^\[[^\]]+\]\s*", "", combined_text or "", flags=re.MULTILINE).strip()
    # Derive title/subject from first heading or sentence when Auto-Extracted Book
    first_line = next((ln.strip().lstrip("# ") for ln in combined_text.splitlines() if ln.strip()), "")
    if not book.config.title or book.config.title == "Auto-Extracted Book":
        book.config.title = (first_line[:80] if first_line else "Educational Workbook")
    topic = book.config.topic.strip() or book.config.title.strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", combined_text) if len(s.strip()) > 20]
    questions = [s for s in sentences if "?" in s][:6]
    keywords = extract_keywords(combined_text or topic, limit=8)
    section_names = [s["title"] for s in split_script_sections(combined_text)]

    return SourceAnalysis(
        main_topic=topic,
        learning_objectives=[
            f"Explain the core ideas of {topic}.",
            f"Identify key vocabulary and examples in {book.config.subject}.",
            "Apply concepts through guided questions and hands-on activities.",
        ],
        important_facts=sentences[:5] if sentences else [f"{topic} is an essential topic in {book.config.subject}."],
        subtopics=section_names or [k.title() for k in keywords[:4]] or [topic],
        key_concepts=[k.title() for k in keywords[:5]] or [topic],
        characters=["Leo the Curious Learner"],
        vocabulary=[
            {"term": k.title(), "definition": f"An important concept related to {topic}."}
            for k in keywords[:4]
        ],
        existing_questions=questions,
        required_illustrations=[
            f"Cover illustration for {book.config.title}",
            f"Friendly learning illustration for {topic}",
            f"Coloring activity line-art related to {topic}",
        ],
        required_diagrams=[f"Concept diagram explaining {topic}"],
        references=[s.filename for s in book.sources],
        must_preserve_content=sentences[:5],
        summary=f"Structured educational workbook on {topic} for {book.config.age_group} ({book.config.grade}).",
        provider_used="local",
    )


async def generate_book_outline(
    book: BookProject,
    analysis: SourceAnalysis,
) -> BookOutline:
    script_text_full = (book.script_text or "").strip()
    detected_sections = split_script_sections(script_text_full)
    requested_pages = book.config.page_count
    is_auto = requested_pages <= 0
    if is_auto:
        # Estimate natural page count from sequential sections, subtopics, and source length
        total_words = len((book.prompt_text + " " + book.script_text).split())
        sec_min = (len(detected_sections) * 2 + 6) if len(detected_sections) >= 2 else 0
        word_est = round(total_words / 110) + 6 if total_words > 1000 else round(total_words / 180) + 4
        content_pages = max(4, sec_min, len(analysis.subtopics) + 2, word_est)
        target_pages = min(36, max(16 if content_pages >= 10 else 8, content_pages))
        count_instruction = (
            f"Produce a JSON object with a 'pages' array of at least {target_pages} pages "
            "(Cover, Index, every Part/Chapter, Exercises, Challenge, and Project if present) so ALL supplied content, sections, and activities fit cleanly without cramming or omitting later parts. "
            "NEVER invent extra repeated QUICK REVISION filler pages or Answer Key pages unless explicitly requested."
        )
    else:
        target_pages = requested_pages
        count_instruction = f"Produce a JSON object with a 'pages' array of exactly {target_pages} page specs."

    system_prompt = (
        "You are an educational book architect. " + count_instruction + " Each item in 'pages' must have: "
        "page_number (int starting at 1), page_type (one of: cover, introduction, "
        "table_of_contents, explanation, scientific_diagram, story, mcq, matching, "
        "coloring, fill_blanks, true_false, word_search, label_diagram, revision, answer_key, back_cover), "
        "title, chapter, story_id (string like 'story_1', 'story_2' or null), "
        "content_description, design_purpose, requires_illustration (bool), "
        "requires_diagram (bool), activity_type (string or null), "
        "preferred_layout (one of: hero_top, split_2col, text_focus, activity_grid — chosen using content type, word/paragraph density, illustration count/aspect, exercises, and available page height). "
        "Include table_of_contents and back_cover when page count >= 6. "
        "BALANCED PAGE DENSITY RULE: Group 2-3 short exercises (e.g. Exercise 1+2+3 or Exercise 4+5) together on one A4 page — NEVER leave a single 4- or 5-item exercise alone on a mostly blank page! "
        "SELECTIVE VISUAL PLACEMENT RULE (CRITICAL): Set requires_illustration=true ONLY on cover, story, coloring, or pages whose main teaching focus is a real-world wordless scene! "
        "Set requires_illustration=false on introduction, Curiosity, and readiness pages (to avoid garbled AI text on question-heavy openers), as well as on activity worksheets, drills, tables, multilingual word lists, abacus/place-value practice, number lines, skip counting, and comparison exercises (those use crisp vector SVG widgets and emoji tiles instead of AI raster images). "
        "Set requires_diagram=true ONLY when the page teaches a concept map, cycle, labeled parts, or process diagram. "
        "CRITICAL STORY & SECTION RULE: If the script contains multiple stories or sections, assign consecutive pages to Section/Story 1 FIRST (all using the exact same clean 'chapter' name and 'story_id'), then consecutive pages to Section/Story 2 next, in chronological narrative order. NEVER include script-reference prefixes like 'Part 1:', 'Part 2:', 'Section 3:', '(Story)', '(Worksheet)', or 'Reading Page —' in student-facing 'chapter' or 'title' fields (use clean labels like 'My Pet Animal', 'Words to Learn', 'Exercises'). NEVER summarize all stories together on every page, and NEVER invent essay topics like 'Character analysis' or 'Symbolism'. "
        "CRITICAL: Create ONLY what is explicitly asked in the user's supplied script/prompt — nothing extra. "
        "Follow the EXACT sections, order, concepts, and activities in the script/prompt. "
        "Do NOT invent or add unrequested pages (NEVER add scientific_diagram, process_diagram, answer_key, revision, story, mcq, coloring, matching, "
        "word_search, fill_blanks, true_false, or label_diagram unless they are actually present in the script or explicitly requested)."
    )
    detected_match = re.search(r"(?:BOOK\s+PAGE\s+\d+\s+OF\s+|PAGE\s+\d+\s+OF\s+)(\d+)", script_text_full, re.IGNORECASE)
    detected_pages = int(detected_match.group(1)) if detected_match else 0
    effective_count_label = (
        f"{detected_pages} (preserve ALL {detected_pages} pages from the script)"
        if is_auto and detected_pages > 0
        else (f"Auto (around {target_pages} pages to fit all content)" if is_auto else str(target_pages))
    )
    sections_summary = ""
    if detected_sections:
        lines = [
            f"- {s['story_id']}: {s['title']} ({len(s['text'].split())} words)"
            for s in detected_sections
        ]
        sections_summary = (
            f"Sequential Script Sections — ALL {len(detected_sections)} MUST appear in order with at least 1 page each "
            f"(sections with 6+ Exercise/Activity/Scene items need 4-5 pages; NEVER emit duplicate 'Check yourself' pages if a final 'Reflect' section exists):\n"
            + "\n".join(lines)
            + "\n"
        )

    stripped_script = _strip_teacher_answer_key(script_text_full)
    if len(stripped_script) <= 28000:
        script_excerpt = stripped_script
    elif detected_sections:
        per_sec = max(500, 26000 // max(1, len(detected_sections)))
        script_excerpt = "\n\n".join(
            f"## {s['title']}\n{s['text'][:per_sec]}" for s in detected_sections
        )
    else:
        script_excerpt = stripped_script[:28000]
    user_prompt = (
        f"Title: {book.config.title}\n"
        f"Subject: {book.config.subject}\n"
        f"Age Group: {book.config.age_group}\n"
        f"Page Count: {effective_count_label}\n"
        f"Main Topic: {analysis.main_topic}\n"
        f"Subtopics: {', '.join(analysis.subtopics)}\n"
        f"{sections_summary}"
        f"Learning Objectives: {', '.join(analysis.learning_objectives)}\n"
        f"Prompt: {book.prompt_text}\n"
        f"Script Excerpt:\n{script_excerpt}\n"
    )

    ai_json, provider_used = await ai_service.generate_json_with_fallback(
        user_prompt,
        system_prompt=system_prompt,
        preferred=book.config.ai_provider,
        book_id=book.book_id,
    )

    raw_pages = (
        ai_json
        if isinstance(ai_json, list)
        else (
            (ai_json.get("pages") or ai_json.get("outline") or ai_json.get("book_outline"))
            if isinstance(ai_json, dict)
            else None
        )
    )

    if isinstance(raw_pages, list) and len(raw_pages) >= 1:
        specs: List[OutlinePageSpec] = []
        valid_types = {pt.value for pt in PageType}
        book_hint = (f"{book.config.title} {book.config.subject} {(book.script_text or '')[:600]}").lower()
        is_storybook = False
        _, avail_h_mm = available_content_size_mm(book)
        for idx, raw in enumerate(raw_pages, start=1):
            if not isinstance(raw, dict):
                continue
            raw_type = str(raw.get("page_type", "explanation")).lower()
            pt = PageType(raw_type) if raw_type in valid_types else PageType.EXPLANATION
            desc = str(raw.get("content_description", ""))
            req_ill = bool(raw.get("requires_illustration", False))
            req_diag = bool(raw.get("requires_diagram", False))
            user_pref_layout = getattr(book.config, "layout_preference", "auto")
            ai_pref = user_pref_layout if user_pref_layout in VALID_PAGE_LAYOUTS else raw.get("preferred_layout")
            layout = select_preferred_layout(
                pt,
                word_count=len(desc.split()) * 5 if desc else (160 if pt == PageType.STORY else 180),
                paragraph_count=3 if pt in (PageType.STORY, PageType.EXPLANATION) else 2,
                illustration_count=1 if (req_ill or req_diag) else 0,
                activity_item_count=4 if raw.get("activity_type") else 0,
                avail_height_mm=avail_h_mm,
                ai_choice=ai_pref,
            )
            specs.append(
                OutlinePageSpec(
                    page_number=idx,
                    page_type=pt,
                    title=str(raw.get("title", f"Page {idx}")),
                    chapter=str(raw.get("chapter", "")),
                    story_id=raw.get("story_id"),
                    content_description=desc,
                    design_purpose=str(raw.get("design_purpose", "")),
                    requires_illustration=req_ill,
                    requires_diagram=req_diag,
                    activity_type=raw.get("activity_type"),
                    preferred_layout=layout,
                )
            )

        # Ensure sequential story alignment & source_excerpt scoping whenever multi-section scripts exist
        if detected_sections:
            # Guarantee every detected section receives at least 1 page (and dense sections 250+ words get >= 2 slots in Auto mode)
            def _is_body_spec(sp: OutlinePageSpec) -> bool:
                return (
                    sp.page_type not in (PageType.COVER, PageType.TABLE_OF_CONTENTS, PageType.BACK_COVER, PageType.ANSWER_KEY, PageType.REVISION)
                    and "copyright" not in (sp.title or "").lower()
                    and "answer key" not in (sp.title or "").lower()
                    and "answer key" not in (sp.chapter or "").lower()
                )

            def _min_slots_for_sec(sec: dict) -> int:
                if not is_auto:
                    return 1
                ex_hits = _count_distinct_exercise_blocks(sec["text"])
                if ex_hits >= 5:
                    return min(5, max(3, (ex_hits + 1) // 2))
                if len(sec["text"].split()) >= 250 and len(detected_sections) <= 14:
                    return 2
                return 1

            min_body_needed = sum(_min_slots_for_sec(sec) for sec in detected_sections)
            min_body_needed = min(min_body_needed, 32)
            body_indices = [i for i, sp in enumerate(specs) if _is_body_spec(sp)]
            if is_auto and len(body_indices) < max(len(detected_sections), min_body_needed):
                # Append placeholder body specs before back_cover so NO later part (Challenge/Project/Exercises/Reflect) is ever dropped
                insert_at = next(
                    (i for i, sp in enumerate(specs) if sp.page_type == PageType.BACK_COVER),
                    len(specs),
                )
                deficit = max(len(detected_sections), min_body_needed) - len(body_indices)
                for extra_i in range(deficit):
                    specs.insert(
                        insert_at + extra_i,
                        OutlinePageSpec(
                            page_number=len(specs) + 1,
                            page_type=PageType.EXPLANATION,
                            title=f"Activity Page {extra_i + 1}",
                            chapter="",
                            content_description="Complete sequential content and activities from the supplied script section.",
                            design_purpose="Preserve every supplied section cleanly without omission.",
                            requires_illustration=False,
                            requires_diagram=False,
                            preferred_layout="activity_grid",
                        ),
                    )
                body_indices = [i for i, sp in enumerate(specs) if _is_body_spec(sp)]
            if body_indices:
                allocs = _allocate_pages_across_sections(detected_sections, len(body_indices))
                for pos, alloc in zip(body_indices, allocs):
                    sp = specs[pos]
                    sp.chapter = alloc["chapter"]
                    sp.story_id = alloc["story_id"]
                    sp.source_excerpt = _strip_teacher_answer_key(alloc["source_excerpt"] or "").strip()
                    t_low = (sp.title or "").lower()
                    # Disable AI raster image when excerpt asks for exact countable quantities (dots, seats, abacus values)
                    ex_low = (sp.source_excerpt or "").lower()
                    if sp.page_type != PageType.COVER and re.search(
                        r"\b(rows?\s+of\s+\d+\s+dots|seats?\s+in\s+the\s+picture|cinema\s+picture|count\s+and\s+write\s+the\s+number\s+of\s+columns|spike\s+abacus|t\s+has\s+\d+\s+beads)\b",
                        ex_low,
                    ):
                        sp.requires_illustration = False
                    # Disable AI raster images on Introduction/Curiosity/readiness pages to prevent garbled text
                    # and promote readiness worksheet slices to EXPLANATION
                    if sp.page_type == PageType.INTRODUCTION or (
                        sp.page_type not in (PageType.COVER, PageType.STORY, PageType.COLORING)
                        and re.search(
                            r"\b(curiosity|readiness|warm[- ]?up|let\s+us\s+find\s+out|what\s+do\s+i\s+already\s+know)\b",
                            f"{t_low} {(sp.chapter or '').lower()}",
                        )
                    ):
                        sp.requires_illustration = False
                        if sp.page_type == PageType.INTRODUCTION and re.search(
                            r"\b(let\s+us\s+find\s+out|question|count\s+and\s+write|show\s+what\s+you\s+know|exercise)\b",
                            ex_low,
                        ):
                            sp.page_type = PageType.EXPLANATION
                    if (
                        "analysis" in t_low
                        or "symbolism" in t_low
                        or "plot structure" in t_low
                        or "setting descriptions" in t_low
                        or "teacher's note" in t_low
                        or "part " in t_low and " of " in t_low
                        or t_low.startswith("activity page ")
                        or t_low.strip() == (sp.chapter or "").strip().lower()
                        or not any(w in t_low for w in alloc["chapter"].lower().split() if len(w) > 3)
                    ):
                        sp.title = alloc["title"]
                        sp.content_description = (
                            f"Sequential content ('{alloc['title']}') from '{alloc['chapter']}' only. "
                            "Preserve all tables, exercises, and exact given statements verbatim (no teacher notes cards)."
                        )

        # Always order: Cover (1) -> Table of Contents (2) -> Body pages (3..N-1) -> Back Cover (N)
        # Never include ANSWER_KEY pages in student books
        covers = [s for s in specs if s.page_type == PageType.COVER]
        tocs = [s for s in specs if s.page_type == PageType.TABLE_OF_CONTENTS]
        backs = [s for s in specs if s.page_type == PageType.BACK_COVER]
        bodies = [
            s for s in specs
            if s.page_type not in (PageType.COVER, PageType.TABLE_OF_CONTENTS, PageType.BACK_COVER, PageType.ANSWER_KEY)
            and "answer key" not in (s.title or "").lower()
            and "answer key" not in (s.chapter or "").lower()
            and "answer key" not in (s.content_description or "").lower()
            and "correct answers for teacher" not in (s.design_purpose or "").lower()
        ]
        # Drop redundant QUICK REVISION / duplicate Reflect checklist page when a Check yourself / Reflect page already exists
        has_reflect_page = any(
            re.search(r"\b(check\s+yourself|let'?s\s+reflect|tick\s+what\s+you\s+can)\b", f"{b.title} {b.content_description}", re.IGNORECASE)
            for b in bodies
        )
        if has_reflect_page:
            filtered_bodies = [
                b for b in bodies
                if not (
                    b.page_type == PageType.REVISION
                    or (
                        re.search(r"\b(quick\s+revision|reflect\s+on\s+your)\b", f"{b.title} {b.content_description}", re.IGNORECASE)
                        and not re.search(r"\b(check\s+yourself|let'?s\s+reflect)\b", b.title or "", re.IGNORECASE)
                    )
                )
            ]
            if filtered_bodies:
                bodies = filtered_bodies
        # Always guarantee a Table of Contents right after Cover when the book has >= 6 pages
        if not tocs and len(covers + bodies + backs) >= 6:
            tocs = [
                OutlinePageSpec(
                    page_number=2,
                    page_type=PageType.TABLE_OF_CONTENTS,
                    title="Table of Contents",
                    chapter="Front Matter",
                    content_description="Index of chapters, topics, and page ranges.",
                    design_purpose="Clean table of contents listing every section and its page range.",
                )
            ]
        specs = covers + tocs + bodies + backs
        for idx, sp in enumerate(specs, start=1):
            sp.page_number = idx

        return BookOutline(book_id=book.book_id, pages=specs, provider_used=provider_used)

    return _local_outline(book, analysis)


def _local_outline(book: BookProject, analysis: SourceAnalysis) -> BookOutline:
    detected_sections = split_script_sections(book.script_text or "")
    default_n = max(10, len(detected_sections) * 3 + 3) if len(detected_sections) >= 2 else max(8, len(analysis.subtopics) + 4)
    n = book.config.page_count if book.config.page_count > 0 else default_n
    topic = analysis.main_topic or book.config.title
    book_hint = (f"{book.config.title} {book.config.subject} {(book.script_text or '')[:600]}").lower()
    is_storybook = False

    if is_storybook:
        pages: List[OutlinePageSpec] = [
            OutlinePageSpec(
                page_number=1,
                page_type=PageType.COVER,
                title=book.config.title,
                chapter="Cover",
                content_description=f"Front cover for {book.config.title}.",
                design_purpose="Vibrant front cover with title, subtitle, and hero illustration.",
                requires_illustration=True,
            ),
            OutlinePageSpec(
                page_number=2,
                page_type=PageType.TABLE_OF_CONTENTS,
                title="Table of Contents",
                chapter="Front Matter",
                content_description="Index of stories and page ranges.",
                design_purpose="Clean table of contents listing each story and its page range.",
            ),
        ]
        middle_slots = max(1, n - 3)
        _, avail_h_mm = available_content_size_mm(book)

        if detected_sections:
            allocs = _allocate_pages_across_sections(detected_sections, middle_slots)
            for offset, alloc in enumerate(allocs):
                pg_num = 3 + offset
                pages.append(
                    OutlinePageSpec(
                        page_number=pg_num,
                        page_type=PageType.STORY,
                        title=alloc["title"],
                        chapter=alloc["chapter"],
                        story_id=alloc["story_id"],
                        source_excerpt=alloc["source_excerpt"],
                        content_description=(
                            f"Sequential narrative scene ({alloc['title']}) exclusively from '{alloc['chapter']}'."
                        ),
                        design_purpose="Balanced storybook page with illustration and rich narrative text.",
                        requires_illustration=True,
                        preferred_layout=select_preferred_layout(
                            PageType.STORY,
                            word_count=110 if offset % 2 == 0 else 190,
                            paragraph_count=2 if offset % 2 == 0 else 3,
                            illustration_count=1,
                            avail_height_mm=avail_h_mm,
                        ),
                    )
                )
        else:
            subtopics = analysis.subtopics or [topic]
            pages_per_sub = max(1, middle_slots // max(1, len(subtopics)))
            for offset in range(middle_slots):
                pg_num = 3 + offset
                sub_idx = min(len(subtopics) - 1, offset // pages_per_sub)
                sub = subtopics[sub_idx]
                pages.append(
                    OutlinePageSpec(
                        page_number=pg_num,
                        page_type=PageType.STORY,
                        title=sub,
                        chapter=sub,
                        story_id=f"story_{sub_idx + 1}",
                        content_description=f"Story section about {sub} based on the user's script.",
                        design_purpose="Clean storybook page with illustration and story text.",
                        requires_illustration=True,
                        preferred_layout=select_preferred_layout(
                            PageType.STORY,
                            word_count=110 if offset % 2 == 0 else 190,
                            paragraph_count=2 if offset % 2 == 0 else 3,
                            illustration_count=1,
                            avail_height_mm=avail_h_mm,
                        ),
                    )
                )
        pages.append(
            OutlinePageSpec(
                page_number=len(pages) + 1,
                page_type=PageType.BACK_COVER,
                title="Back Cover",
                chapter="Back Cover",
                content_description=f"Closing back cover for {book.config.title}.",
                design_purpose="Clean closing back cover.",
            )
        )
        return BookOutline(book_id=book.book_id, pages=pages, provider_used="local_storybook")

    if n == 8:
        pages = [
            OutlinePageSpec(
                page_number=1,
                page_type=PageType.COVER,
                title=book.config.title,
                chapter="Cover",
                content_description=f"Front cover for {book.config.title} ({book.config.age_group}, {book.config.grade}).",
                design_purpose="Vibrant front cover with title, subtitle, age badge, and hero illustration.",
                requires_illustration=True,
            ),
            OutlinePageSpec(
                page_number=2,
                page_type=PageType.INTRODUCTION,
                title="Introduction & Learning Objectives",
                chapter="Front Matter",
                content_description="Welcome note, book overview, and clear learning objectives for young learners.",
                design_purpose="Structured welcome box, numbered learning objectives, and study tip.",
                requires_illustration=True,
            ),
            OutlinePageSpec(
                page_number=3,
                page_type=PageType.EXPLANATION,
                title=f"What Is {topic}?" if "environment" not in topic.lower() else "What Is the Environment?",
                chapter="Chapter 1",
                content_description="Clear, age-appropriate explanation with key facts and vocabulary callouts.",
                design_purpose="Two-zone educational layout with hero illustration and vocabulary box.",
                requires_illustration=True,
            ),
            OutlinePageSpec(
                page_number=4,
                page_type=PageType.SCIENTIFIC_DIAGRAM,
                title="Components of the Environment" if "environment" in topic.lower() else f"Key Parts of {topic}",
                chapter="Chapter 1",
                content_description="Labeled educational diagram showing living and non-living components and how they interact.",
                design_purpose="Clean vector diagram with labeled nodes, connectors, and summary callouts.",
                requires_diagram=True,
            ),
            OutlinePageSpec(
                page_number=5,
                page_type=PageType.STORY,
                title=f"A Short Story About {topic}",
                chapter="Chapter 2",
                content_description="Short illustrated story reinforcing how everyday actions care for the world around us.",
                design_purpose="Storybook layout with character illustration and moral takeaway box.",
                requires_illustration=True,
            ),
            OutlinePageSpec(
                page_number=6,
                page_type=PageType.MCQ,
                title="Multiple-Choice Quiz",
                chapter="Activities",
                content_description="Four age-appropriate multiple-choice questions with A/B/C/D options.",
                design_purpose="Clean workbook quiz layout with bubble choices and student answer boxes.",
                activity_type="mcq",
            ),
            OutlinePageSpec(
                page_number=7,
                page_type=PageType.MATCHING,
                title="Matching & Coloring Activity",
                chapter="Activities",
                content_description="Match items on the left to their pairs on the right, plus a black-and-white coloring scene.",
                design_purpose="Split activity page: matching columns on top and clean line-art coloring box below.",
                requires_illustration=True,
                activity_type="matching_coloring",
            ),
            OutlinePageSpec(
                page_number=8,
                page_type=PageType.REVISION,
                title="Revision & Answer Key",
                chapter="Review",
                content_description="Quick recap of key points and complete answer key for the quiz and matching activity.",
                design_purpose="Two-section review sheet with bullet summary and clear answer key table.",
                activity_type="answer_key",
            ),
        ]
        return BookOutline(book_id=book.book_id, pages=pages, provider_used="local")

    # Flexible outline for any other page_count
    pages: List[OutlinePageSpec] = []
    pages.append(
        OutlinePageSpec(
            page_number=1,
            page_type=PageType.COVER,
            title=book.config.title,
            chapter="Cover",
            content_description=f"Front cover for {book.config.title}.",
            design_purpose="Front cover with hero illustration and branding.",
            requires_illustration=True,
        )
    )
    if n >= 3:
        pages.append(
            OutlinePageSpec(
                page_number=2,
                page_type=PageType.INTRODUCTION,
                title="Introduction & Learning Objectives",
                chapter="Front Matter",
                content_description="Introduction and learning goals.",
                design_purpose="Welcome and objectives layout.",
            )
        )
    middle_count = max(0, n - len(pages) - (1 if n >= 2 else 0))
    cycle = [
        (PageType.EXPLANATION, "Core Concept", True, False, None),
    ]
    for i in range(middle_count):
        pt, label, ill, diag, act = cycle[i % len(cycle)]
        subtopic = analysis.subtopics[i % len(analysis.subtopics)] if analysis.subtopics else topic
        pages.append(
            OutlinePageSpec(
                page_number=len(pages) + 1,
                page_type=pt,
                title=f"{subtopic}: {label}",
                chapter=f"Chapter {(i // 2) + 1}",
                content_description=f"{label} covering {subtopic}.",
                design_purpose=f"Structured {pt.value} page.",
                requires_illustration=ill,
                requires_diagram=diag,
                activity_type=act,
            )
        )
    if len(pages) < n:
        wants_ak = any(k in (book.prompt_text + " " + book.script_text).lower() for k in ("answer key", "answers", "solutions"))
        pages.append(
            OutlinePageSpec(
                page_number=n,
                page_type=PageType.ANSWER_KEY if wants_ak else PageType.EXPLANATION,
                title="Answer Key" if wants_ak else f"{topic}: Summary",
                chapter="Review" if wants_ak else "Summary",
                content_description="Complete answer key for requested activities." if wants_ak else f"Clear kid-friendly summary of {topic}.",
                design_purpose="Answer key." if wants_ak else "Summary page.",
                activity_type="answer_key" if wants_ak else None,
            )
        )
    return BookOutline(book_id=book.book_id, pages=pages, provider_used="local")
