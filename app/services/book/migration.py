from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple
from app.schemas.book import BlockType, ContentBlock, PageData, PageType


def group_toc_entries(pages: List[PageData]) -> List[Tuple[str, str]]:
    """
    Groups consecutive book pages by story_id, chapter_id, chapter, or base title
    (excluding cover, copyright, TOC, and back cover) and returns [(title, 'start–end')].
    """
    toc_items: List[Tuple[str, str]] = []
    current_key: Optional[str] = None
    current_title: str = ""
    start_pg: str = ""
    end_pg: str = ""

    generic_chapters = {
        "",
        "front matter",
        "back matter",
        "lesson",
        "cover",
        "back cover",
        "activities",
        "review",
        "summary",
    }

    for p in pages:
        if p.page_type in (PageType.COVER, PageType.TABLE_OF_CONTENTS, PageType.BACK_COVER):
            continue
        raw_title = (p.title or "").strip() or f"Page {p.page_number}"
        if "copyright" in raw_title.lower():
            continue

        pg_num = str(p.display_page_number or p.page_number)
        base_title = raw_title.split(":")[0].strip() if ":" in raw_title else raw_title
        ch = (p.chapter or "").strip()
        ch_low = ch.lower()
        is_generic_bucket = ch_low in generic_chapters
        is_numbered_story_label = bool(re.match(r"^(story|chapter|unit|part)\s*\d+$", ch_low))

        story_id = getattr(p, "story_id", None)
        chapter_id = getattr(p, "chapter_id", None)

        if story_id:
            group_key = f"story:{story_id}"
            display_title = ch if (ch and not is_generic_bucket and not is_numbered_story_label) else base_title
        elif chapter_id:
            group_key = f"chap_id:{chapter_id}"
            display_title = ch if (ch and not is_generic_bucket and not is_numbered_story_label) else base_title
        elif ch and not is_generic_bucket:
            group_key = f"chap:{ch_low}"
            display_title = base_title if is_numbered_story_label else ch
        else:
            group_key = f"title:{base_title.lower()}"
            display_title = base_title

        if current_key is not None and group_key == current_key:
            end_pg = pg_num
        else:
            if current_key is not None:
                pg_range = f"{start_pg}–{end_pg}" if start_pg != end_pg else start_pg
                toc_items.append((current_title, pg_range))
            current_key = group_key
            current_title = display_title
            start_pg = pg_num
            end_pg = pg_num

    if current_key is not None:
        pg_range = f"{start_pg}–{end_pg}" if start_pg != end_pg else start_pg
        toc_items.append((current_title, pg_range))

    return toc_items


def default_template_for_page_type(pt: PageType) -> str:
    if pt == PageType.COVER:
        return "cover"
    if pt == PageType.TABLE_OF_CONTENTS:
        return "toc"
    if pt in (PageType.MCQ, PageType.QUIZ, PageType.ASSESSMENT):
        return "quiz"
    if pt == PageType.MATCHING:
        return "matching"
    if pt in (
        PageType.COLORING,
        PageType.WORD_SEARCH,
        PageType.FILL_BLANKS,
        PageType.TRUE_FALSE,
        PageType.LABEL_DIAGRAM,
        PageType.DRAWING,
        PageType.OBSERVATION,
        PageType.PUZZLE,
    ):
        return "activity"
    if pt == PageType.ANSWER_KEY:
        return "answer_key"
    if pt == PageType.BACK_COVER:
        return "back_cover"
    return "lesson"


def _extract_media_from_elements(page: PageData) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    for el in page.elements:
        if el.element_type.value in ("illustration", "svg_diagram", "image"):
            if el.asset_id or el.asset_path or el.svg_markup:
                return el.asset_id, el.asset_path, el.svg_markup
    return None, None, None


def migrate_page_to_blocks(page: PageData) -> PageData:
    """
    Idempotently migrates a legacy element/content_data PageData into the unified
    template_id + ordered ContentBlock representation so existing projects open cleanly.
    """
    if not page.template_id:
        page.template_id = default_template_for_page_type(page.page_type)

    if page.blocks:
        return page

    pt = page.page_type
    cd = page.content_data or {}
    blocks: List[ContentBlock] = []
    asset_id, asset_path, svg_markup = _extract_media_from_elements(page)

    def _add(
        suffix: str,
        btype: BlockType,
        slot: str = "main",
        slot_size: str = "md",
        title: str = "",
        text: str = "",
        items: Optional[List[Any]] = None,
        data: Optional[Dict[str, Any]] = None,
        with_media: bool = False,
    ) -> None:
        blocks.append(
            ContentBlock(
                block_id=f"{page.page_id}_{suffix}",
                block_type=btype,
                slot=slot,
                slot_size=slot_size,
                title=title,
                text=text,
                items=items or [],
                asset_id=asset_id if with_media else None,
                asset_path=asset_path if with_media else None,
                svg_markup=svg_markup if with_media else None,
                data=data or {},
            )
        )

    if pt == PageType.COVER:
        _add(
            "heading",
            BlockType.HEADING,
            slot="header",
            slot_size="lg",
            title=str(cd.get("badge", "")),
            text=str(cd.get("title", page.title)),
            data={"subtitle": str(cd.get("subtitle", ""))},
        )
        if asset_id or asset_path or svg_markup:
            _add("cover_img", BlockType.IMAGE_SLOT, slot="main", slot_size="lg", with_media=True)

    elif pt == PageType.TABLE_OF_CONTENTS:
        _add("toc", BlockType.TOC_LIST, slot="main", slot_size="full", title="Table of Contents")

    elif pt in (PageType.INTRODUCTION, PageType.LEARNING_OBJECTIVES, PageType.PREFACE):
        if cd.get("welcome_text"):
            _add("welcome", BlockType.PARAGRAPH, slot="main", text=str(cd.get("welcome_text")))
        objs = [str(o) for o in (cd.get("objectives") or []) if o]
        if objs:
            _add("objectives", BlockType.BULLET_LIST, slot="main", title="Learning Objectives", items=objs)
        if asset_id or asset_path or svg_markup:
            _add("img", BlockType.IMAGE_SLOT, slot="aside", slot_size="md", with_media=True)
        if cd.get("tip_box"):
            _add("tip", BlockType.CALLOUT, slot="footer", title="Study Tip", text=str(cd.get("tip_box")))

    elif pt == PageType.EXPLANATION:
        if asset_id or asset_path or svg_markup:
            _add("img", BlockType.IMAGE_SLOT, slot="aside", slot_size="md", with_media=True)
        paras = [str(p) for p in (cd.get("paragraphs") or []) if str(p).strip()]
        if paras:
            _add("body", BlockType.PARAGRAPH, slot="main", text="\n\n".join(paras))
        math_exprs = [str(m) for m in (cd.get("math_expressions") or []) if str(m).strip()]
        if math_exprs:
            _add("math", BlockType.MATH_EXPRESSION, slot="main", title="Key Formulas & Expressions", items=math_exprs)
        for t_idx, tbl in enumerate(cd.get("tables") or []):
            if isinstance(tbl, list) and tbl:
                _add(f"table_{t_idx}", BlockType.TABLE, slot="main", items=tbl)
        qa_pairs = cd.get("qa_pairs") or []
        if qa_pairs:
            qa_items = [
                f"{q.get('question', '')}" + (f"  —  {q.get('answer', '')}" if q.get("answer") else "")
                for q in qa_pairs if isinstance(q, dict)
            ]
            if qa_items:
                _add("qa", BlockType.NUMBERED_LIST, slot="main", title="Practice Questions & Answers", items=qa_items)
        defs = cd.get("definitions") or []
        if defs:
            _add("defs", BlockType.DEFINITION, slot="main", title="Key Definitions", items=defs)
        practice_items = [str(x) for x in (cd.get("practice_items") or []) if str(x).strip()]
        if practice_items:
            _add("practice", BlockType.FILL_BLANK, slot="main", text="Practice Time", items=practice_items)
        if cd.get("rule_callout"):
            _add("rule", BlockType.CALLOUT, slot="main", title="Remember", text=str(cd.get("rule_callout")))
        if cd.get("answers_text"):
            _add("answers", BlockType.CALLOUT, slot="footer", title="Answers", text=str(cd.get("answers_text")))
        is_story_page = bool(getattr(page, "story_id", None)) or (getattr(page, "template_id", None) == "story")
        if not is_story_page:
            vocab = cd.get("vocabulary") or []
            if vocab:
                v_items = [f"{v.get('term', '')}: {v.get('definition', '')}" for v in vocab if isinstance(v, dict)]
                if v_items:
                    _add("vocab", BlockType.BULLET_LIST, slot="main", title="Key Words", items=v_items)
            if cd.get("did_you_know"):
                _add("fact", BlockType.CALLOUT, slot="footer", title="Did You Know?", text=str(cd.get("did_you_know")))

    elif pt in (PageType.SCIENTIFIC_DIAGRAM, PageType.PROCESS_DIAGRAM):
        if cd.get("intro"):
            _add("intro", BlockType.PARAGRAPH, slot="main", text=str(cd.get("intro")))
        if asset_id or asset_path or svg_markup:
            _add("diagram", BlockType.IMAGE_SLOT, slot="main", slot_size="lg", with_media=True)
        if cd.get("takeaway"):
            _add("takeaway", BlockType.CALLOUT, slot="footer", title="Key Takeaway", text=str(cd.get("takeaway")))

    elif pt == PageType.STORY:
        if asset_id or asset_path or svg_markup:
            _add("story_img", BlockType.IMAGE_SLOT, slot="aside", slot_size="md", with_media=True)
        paras = [str(p) for p in (cd.get("paragraphs") or []) if str(p).strip()]
        if paras:
            _add("story_body", BlockType.PARAGRAPH, slot="main", text="\n\n".join(paras))
        # Removed Story Lesson callout on every page per user request
        # if cd.get("moral"):
        #     _add("moral", BlockType.CALLOUT, slot="footer", title="Story Lesson", text=str(cd.get("moral")))

    elif pt in (PageType.MCQ, PageType.QUIZ, PageType.ASSESSMENT):
        if cd.get("instructions"):
            _add("instr", BlockType.PARAGRAPH, slot="header", text=str(cd.get("instructions")))
        questions = cd.get("questions") or []
        if questions:
            _add("mcq", BlockType.QUIZ_MCQ, slot="main", slot_size="full", items=questions)

    elif pt == PageType.MATCHING:
        _add(
            "match",
            BlockType.MATCHING,
            slot="main",
            slot_size="full",
            title=str(cd.get("matching_instructions", "Draw a line to match each item on the left to its pair on the right.")),
            data={
                "left_items": cd.get("left_items") or [],
                "right_items": cd.get("right_items") or [],
            },
        )
        if asset_id or asset_path or svg_markup:
            _add(
                "match_img",
                BlockType.IMAGE_SLOT,
                slot="footer",
                slot_size="md",
                title=str(cd.get("coloring_instructions", "")),
                with_media=True,
            )

    elif pt == PageType.COLORING:
        _add(
            "color_instr",
            BlockType.CALLOUT,
            slot="header",
            text=str(cd.get("coloring_instructions") or cd.get("instructions") or "Follow the color key and bring the illustration to life!"),
        )
        if asset_id or asset_path or svg_markup:
            _add("color_img", BlockType.IMAGE_SLOT, slot="main", slot_size="full", with_media=True)

    elif pt == PageType.WORD_SEARCH:
        _add(
            "ws",
            BlockType.WORD_SEARCH,
            slot="main",
            slot_size="full",
            text=str(cd.get("instructions", "Find and circle all the hidden words in the grid below.")),
            items=cd.get("words") or [],
            data={"grid": cd.get("grid") or []},
        )

    elif pt == PageType.FILL_BLANKS:
        _add(
            "fb",
            BlockType.FILL_BLANK,
            slot="main",
            slot_size="full",
            text=str(cd.get("instructions", "Fill in each blank.")),
            items=cd.get("items") or [],
        )

    elif pt == PageType.TRUE_FALSE:
        _add(
            "tf",
            BlockType.TRUE_FALSE,
            slot="main",
            slot_size="full",
            text=str(cd.get("instructions", "Circle True or False.")),
            items=cd.get("items") or [],
        )

    elif pt == PageType.REVISION:
        pts = [str(x) for x in (cd.get("summary_points") or []) if x]
        if pts:
            _add("rev", BlockType.NUMBERED_LIST, slot="main", title="Quick Revision", items=pts)
        ak = cd.get("answer_key") or {}
        mcq_ans = ak.get("mcq") or []
        match_ans = ak.get("matching") or []
        if mcq_ans:
            _add(
                "ak_mcq",
                BlockType.BULLET_LIST,
                slot="main",
                title="Quiz Answer Key",
                items=[f"Q{a.get('question_num', i + 1)}: {a.get('answer', '')}" for i, a in enumerate(mcq_ans)],
            )
        if match_ans:
            _add(
                "ak_match",
                BlockType.BULLET_LIST,
                slot="main",
                title="Matching Answer Key",
                items=[f"{m.get('left', '')} → {m.get('right', '')}" for m in match_ans],
            )
        if cd.get("self_check"):
            _add("self_chk", BlockType.CALLOUT, slot="footer", title="Self-Check", text=str(cd.get("self_check")))

    elif pt == PageType.ANSWER_KEY:
        ak = cd.get("answer_key") or {}
        mcq_ans = ak.get("mcq") or []
        match_ans = ak.get("matching") or []
        if mcq_ans:
            _add(
                "ak_mcq",
                BlockType.BULLET_LIST,
                slot="main",
                title="Multiple-Choice Answers",
                items=[f"Q{a.get('question_num')}: {a.get('answer')}" for a in mcq_ans],
            )
        if match_ans:
            _add(
                "ak_match",
                BlockType.BULLET_LIST,
                slot="main",
                title="Matching Answers",
                items=[f"{m.get('left')} → {m.get('right')}" for m in match_ans],
            )

    elif pt == PageType.BACK_COVER:
        if cd.get("blurb"):
            _add("blurb", BlockType.CALLOUT, slot="main", text=str(cd.get("blurb")))
        outcomes = [str(o) for o in (cd.get("outcomes") or []) if o]
        if outcomes:
            _add("outcomes", BlockType.BULLET_LIST, slot="main", title="What Learners Gain", items=outcomes)

    if not blocks:
        # Fallback from text elements if content_data was empty
        for idx, el in enumerate(page.elements):
            if el.content and el.element_type.value in ("heading", "paragraph", "text", "activity"):
                btype = BlockType.HEADING if el.element_type.value == "heading" else BlockType.PARAGRAPH
                blocks.append(
                    ContentBlock(
                        block_id=f"{page.page_id}_el_{idx}",
                        block_type=btype,
                        slot="main",
                        text=el.content,
                    )
                )

    page.blocks = blocks
    return page
