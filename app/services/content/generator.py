from __future__ import annotations

from typing import Any, Dict, List
from app.schemas.book import BookProject, OutlinePageSpec, PageType, SourceAnalysis
from app.services.ai.manager import ai_service
from app.services.content.answer_verifier import verify_mcq_answers
from app.services.content.readability import rewrite_for_grade_level
from app.services.content.word_budgets import compute_budgets_for_page_type, format_budget_prompt


SCHEMA_HINTS: Dict[str, str] = {
    "cover": '{"title": str, "subtitle": str, "badge": str}',
    "introduction": '{"heading": str, "welcome_text": str (30-45 words, warm & simple for kids), "objectives": [3-4 short kid-friendly goals], "tip_box": str (1 short fun tip)}',
    "learning_objectives": '{"heading": str, "welcome_text": str (30-45 words), "objectives": [3-4 short goals], "tip_box": str}',
    "preface": '{"heading": str, "welcome_text": str (30-45 words), "objectives": [3-4 short goals], "tip_box": str}',
    "explanation": '{"heading": str (short kid-friendly title e.g. "Listen and tick", "Word fun", "a or an?" — NEVER include "Part X of Y"), "i_can": str (1 short outcome starting after "I can", e.g. "listen and choose the right picture."), "real_life": str (1 short everyday question tying the page habit to real life), "teacher_tip": str (1-2 crisp lines for the footer: read-aloud prompts, dictation words, or parent tip), "visual_type": "widget" | "scene_illustration" | "diagram" | "none" (choose "widget" for math/abacus/number/chart/counting/language-train pages; "diagram" for cycles/parts/concept maps; "scene_illustration" ONLY for genuine real-world wordless scenes; "none" if pure text/table/activity cards), "illustration_placement": "top" | "card" | "none" (if "card", place [[image]] inside the exact card where it belongs), "illustration_prompt": str (if visual_type="scene_illustration": describe ONLY characters, animals, or objects on a plain background — NO blackboards, NO signs, NO banners, NO books, NO numbered stones, NO text/letters/numbers/Unit/Grade/Scene), "custom_html": str (print-ready workbook HTML using 2-3 balanced WHITE rounded cards per A4 page. EACH top-level card MUST use background:#FFFFFF; (NEVER solid dark/saturated card fills like background:#E11D48, #F59E0B, #0D9488, or #2563EB — put the accent color ONLY in border-left!): <div style="background:#FFFFFF;border-radius:14px;padding:12px 16px;box-shadow:0 3px 12px rgba(15,23,42,0.08);border-left:5.5px solid #COLOR;"><h3>1 Card Title</h3>...</div> with a DIFFERENT border-left accent color per card (#E11D48, #F59E0B, #0D9488, #2563EB, #7C3AED). CRITICAL PRINT RULES: (A) NEVER fill in or reveal answers inside student worksheets! NO "egg - an", NO "I see a bee" when asking students to pick a/an, NO "I saw an dog -> I saw a dog", NO "Answer:", NO "(others take an)". Leave blanks empty so the child solves it. (B) NEVER use <input type="checkbox">, <input type="radio">, or <textarea>! Use these exact CSS classes instead: <span class="wb-chk"></span> (hollow checkbox), <span class="wb-radio"></span> (circle choice), <span class="wb-blank"></span> (solid writing blank), <span class="wb-num-box"></span> (order number box), <div class="write-lines write-lines-plain"><span></span><span></span></div> (plain ruled Answer: lines for words/sentences/short answers), <div class="write-lines"><span></span><span></span></div> (ONLY for arithmetic column working in Maths/Abacus or 4-line cursive in English/Languages), <div class="wb-draw-box">Draw</div> (dashed draw box). (C) TRUE/FALSE items MUST print explicit labels: <span class="wb-choice"><span class="wb-chk"></span> True</span> <span class="wb-choice"><span class="wb-chk"></span> False</span> — NEVER bare checkboxes! Keep multi-digit numbers contiguous ("53" NOT "5 3"). (D) ACTIVITY -> DESIGN MAP: 1) Listen & Tick / Picture Choice: numbered rows with 👂 icon + dashed rounded picture tiles containing emoji + <span class="wb-chk"></span>; 2) Vowel / Word Picture Grid: <div class="wb-tile-grid"> with 4-6 <div class="wb-tile"> cream tiles (icon or [[beads:T:O]]/[[abacus:T:O]] on top, <span class="wb-blank"></span> or label underneath); 3) Read & Answer / Story Beat: <div class="wb-story-box"> (2-3 short large lines left, 1 matching anchor emoji/icon right) + 2 picture-tick questions + 3-picture order row with <span class="wb-num-box"></span> below each; 4) Match Word to Meaning/Picture: <div class="wb-match-row"><div>word •</div><div style="text-align:center;"></div><div>• meaning or icon</div></div> (wide blank middle for pencil lines — NEVER dump "word • ... • meaning" inline); 5) Opposites / Fill Blanks / Fix Mistakes: numbered lines with <span class="wb-blank"></span> or → <span class="wb-blank"></span> (with Help: word bank underneath); 6) Dictation / Writing: numbered <div class="write-lines"><span></span><span></span></div> bands (4-line cursive ONLY in English/Language books; plain ruled Answer: lines for prose/word answers — NEVER list dictation answers on the student card, put them ONLY in teacher_tip!); 7) Odd One Out / Hop Strip: <div class="wb-odd-strip"> containing 4 <div> items; 8) Self-Check & Friend/Family Corner: <div class="wb-2col"> with left card = 3 "I can..." rows + 😊 😐 🙁 circles and right card = "Two stars and a wish" or dashed Family corner box. (E) DETERMINISTIC VISUAL SHORTCODES (MANDATORY whenever mentioned — include ALL items in the source, never omit data!): abacus/spike abacus/T-O beads -> MUST emit [[abacus:T:O]] for EVERY given spike abacus (e.g. T=7,O=2 / T=4,O=9 / T=9,O=0 -> [[abacus:7:2]] [[abacus:4:9]] [[abacus:9:0]]) or [[abacus:blank:N]] for EVERY number to draw (e.g. 45, 72, 99 -> [[abacus:blank:45]] [[abacus:blank:72]] [[abacus:blank:99]]); bracelets/bundles of 10 + loose beads -> MUST emit [[beads:T:O]]; loose countable beads -> [[loosebeads:N]]; ten-frame -> [[tenframe:N]]; number line/hopping forward-backward -> MUST emit [[numberline:start:end:mark]]; skip counting jumps -> [[skipcount:step:start:count]]; number chart/skip-count grid/missing numbers -> MUST emit [[hundredchart:start:end:blank1,blank2]]; comparing two numbers -> [[compare:a:b]]; ordering/stall number cards -> [[numbercards:67|42|89|25|51]] followed by <div class="write-lines write-lines-plain"> below it; word train/sequence -> MUST emit [[wordtrain:w1|w2|w3|w4]]. (F) Use EXACT matching Unicode emojis (🥚 raw egg NOT 🍳 fried egg, 🦉 owl NOT 🔍). NEVER duplicate words next to a choice circle. NO <html>/<body>/<script> tags, NO inline font-family.), "paragraphs": [1-2 concise fallback paragraphs], "rule_callout": str (optional), "practice_items": [list of exercises/activities if present], "tables": [[[str, ...], ...]] (optional)}',
    "scientific_diagram": '{"heading": str, "intro": str (1-2 simple sentences), "diagram": {"center": str, "branches": [{"group": str, "items": [{"label": str, "detail": str (1 short sentence)}]}]}, "takeaway": str}',
    "process_diagram": '{"heading": str, "intro": str (1-2 simple sentences), "diagram": {"center": str, "branches": [{"group": str, "items": [{"label": str, "detail": str (1 short sentence)}]}]}, "takeaway": str}',
    "story": '{"heading": str (short title), "characters": [str], "teacher_tip": str (1 short read-aloud note), "illustration_prompt": str (strictly wordless character/object scene — NO blackboards, NO signs, NO banners, NO numbers/letters/text/Unit/Grade/Scene), "dialogue": [3-6 objects: {"speaker": str (character name), "line": str (1 short spoken sentence directly in quotes), "emoji": str (single friendly FACE, PERSON, or ANIMAL emoji ONLY like 👧 👦 🧒 👩 👨 🐰 🐸 — NEVER symbols like 1234, 🔟, +, ➡, 🎉)}], "moral": str (optional 1 short takeaway)}',
    "mcq": '{"heading": str, "instructions": str, "questions": [2-4 objects based on source: {"question": str, "options": [3-4 strings], "correct_index": int, "explanation": str}]}',
    "quiz": '{"heading": str, "instructions": str, "questions": [2-4 objects based on source: {"question": str, "options": [3-4 strings], "correct_index": int, "explanation": str}]}',
    "matching": '{"heading": str, "matching_instructions": str, "left_items": [3-5 strings from source], "right_items": [3-5 strings from source], "answer_mapping": [{"left": str, "right": str}], "coloring_instructions": str}',
    "word_search": '{"heading": str, "instructions": str, "words": [4-8 uppercase vocabulary words from source]}',
    "fill_blanks": '{"heading": str, "instructions": str, "items": [3-5 objects from source: {"prompt": "sentence with ____", "answer": str}]}',
    "true_false": '{"heading": str, "instructions": str, "items": [3-5 objects from source: {"prompt": str, "answer": "True" or "False"}]}',
    "back_cover": '{"heading": str, "blurb": str (50-80 words), "outcomes": [4 concise strings]}',
    "revision": '{"heading": str, "summary_points": [4-5 concise takeaway strings]}',
    "answer_key": '{"heading": str, "summary_points": [4 takeaway strings]}',
}


def _normalize_ai_content(pt: PageType, data: Dict[str, Any], spec: OutlinePageSpec) -> Dict[str, Any]:
    if "heading" not in data or not data["heading"]:
        data["heading"] = spec.title

    if pt == PageType.EXPLANATION:
        if not isinstance(data.get("paragraphs"), list) or not data["paragraphs"]:
            fallback_txt = data.get("body") or data.get("content") or data.get("text") or spec.content_description
            data["paragraphs"] = [str(fallback_txt)]
        if not isinstance(data.get("vocabulary"), list):
            data["vocabulary"] = []

    if pt == PageType.STORY:
        dialogue = data.get("dialogue")
        if not isinstance(dialogue, list) or not dialogue:
            fallback_txt = str(data.get("story") or data.get("body") or data.get("text") or spec.content_description or "")
            raw_paras = data.get("paragraphs") if isinstance(data.get("paragraphs"), list) and data.get("paragraphs") else [fallback_txt]
            parsed_turns: List[Dict[str, str]] = []
            for idx_p, p in enumerate(raw_paras, start=1):
                txt = str(p).strip()
                if not txt:
                    continue
                parsed_turns.append({"speaker": f"Line {idx_p}", "line": txt, "emoji": "💬"})
            data["dialogue"] = parsed_turns
        if not isinstance(data.get("paragraphs"), list) or not data["paragraphs"]:
            data["paragraphs"] = [
                f'{d.get("speaker", "")}: "{d.get("line", "")}"'.strip(": ")
                for d in data["dialogue"]
                if isinstance(d, dict) and str(d.get("line", "")).strip()
            ]
        if data.get("moral") is None:
            data["moral"] = ""

    if pt in (PageType.INTRODUCTION, PageType.LEARNING_OBJECTIVES, PageType.PREFACE):
        if not data.get("welcome_text"):
            data["welcome_text"] = data.get("intro") or data.get("summary") or spec.content_description
        if not isinstance(data.get("objectives"), list) or not data["objectives"]:
            data["objectives"] = [spec.content_description or spec.title]
        if not data.get("tip_box"):
            data["tip_box"] = "Read carefully, look at the visuals, and try every activity!"

    if isinstance(data.get("questions"), list):
        letter_map = {"A": 0, "B": 1, "C": 2, "D": 3}
        for q in data["questions"]:
            if not isinstance(q, dict):
                continue
            opts = q.get("options") or []
            c_idx = q.get("correct_index")
            if isinstance(c_idx, str):
                c_up = c_idx.strip().upper()[:1]
                c_idx = letter_map.get(c_up, int(c_up) - 1 if c_up.isdigit() else 0)
            if not isinstance(c_idx, int) or c_idx < 0 or (opts and c_idx >= len(opts)):
                ans = str(q.get("correct_answer", q.get("answer", ""))).strip()
                ans_up = ans.upper()[:1]
                if ans_up in letter_map:
                    c_idx = letter_map[ans_up]
                elif ans in opts:
                    c_idx = opts.index(ans)
                else:
                    c_idx = 0
            q["correct_index"] = c_idx

    return data


def _attach_layout_metadata(data: Dict[str, Any], book: BookProject, spec: OutlinePageSpec) -> Dict[str, Any]:
    from app.services.book.planner import select_preferred_layout
    from app.services.design.border_generator import available_content_size_mm

    paras = [str(p) for p in (data.get("paragraphs") or []) if str(p).strip()]
    if not paras and isinstance(data.get("welcome_text"), str):
        paras = [data["welcome_text"]]
    word_count = sum(len(p.split()) for p in paras)
    act_count = (
        len(data.get("questions") or [])
        or len(data.get("items") or [])
        or len(data.get("left_items") or [])
    )
    has_visual = bool(spec.requires_illustration or spec.requires_diagram or data.get("diagram"))
    _, avail_h_mm = available_content_size_mm(book)
    user_pref = getattr(book.config, "layout_preference", "auto")
    ai_choice = user_pref if user_pref in ("hero_top", "split_2col", "text_focus", "activity_grid") else spec.preferred_layout
    chosen = select_preferred_layout(
        spec.page_type,
        word_count=word_count,
        paragraph_count=len(paras),
        illustration_count=1 if has_visual else 0,
        activity_item_count=act_count,
        avail_height_mm=avail_h_mm,
        ai_choice=ai_choice,
    )
    data["_preferred_layout"] = chosen
    return data


def _preserve_mode_a_page_content(
    spec: OutlinePageSpec,
    excerpt: str,
    book: BookProject,
) -> Dict[str, Any] | None:
    """
    Mode A (user-provided content): organizes supplied blocks into structured
    textbook components (worked examples, tables, formula boxes, practice grids,
    rule callouts, answer strips, definitions) and extracts illustration briefs
    without rewriting or losing any original facts/formulas.
    """
    import re

    clean = (excerpt or "").strip()
    if len(clean.split()) < 18:
        return None
    if spec.page_type not in (PageType.STORY, PageType.EXPLANATION, PageType.INTRODUCTION):
        return None

    def _clean_md(s: str) -> str:
        s = s.replace("\\_", "_")
        s = re.sub(r"^\s*#{1,6}\s+", "", s, flags=re.MULTILINE)
        s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
        s = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", s)
        return s.strip()

    blocks = [b.strip() for b in re.split(r"\r?\n\s*\r?\n", clean) if b.strip()]
    paragraphs: List[str] = []
    math_exprs: List[str] = []
    tables: List[List[List[str]]] = []
    qa_pairs: List[Dict[str, str]] = []
    practice_items: List[str] = []
    answers_lines: List[str] = []
    rule_callouts: List[str] = []
    definitions: List[Dict[str, str]] = []
    illustration_briefs: List[str] = []

    in_practice = False
    in_answers = False
    math_re = re.compile(r"(?:\d+\s*[+\-−×÷*/=]\s*\d+|[a-zA-Z]\s*=\s*[\w\s+\-*/().]+)")
    ill_re = re.compile(r"^\*{0,2}illustration\s*\d*\s*:\*{0,2}\s*(.+)$", re.IGNORECASE)
    ans_re = re.compile(r"^\*{0,2}answers?\s*:\*{0,2}\s*(.*)$", re.IGNORECASE)

    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue
        first_clean = _clean_md(lines[0]).lstrip("# ").strip()
        if re.fullmatch(r"-{3,}", lines[0]):
            continue

        # Extract Illustration briefs into image prompts — NEVER print them as body text
        m_ill = ill_re.match(lines[0])
        if m_ill:
            illustration_briefs.append(_clean_md(m_ill.group(1)))
            continue

        # Drop pure duplicate chapter header lines that already match spec.chapter/title
        cleaned_hd = re.sub(
            r"^(?:#{1,4}\s+|(?:story|chapter|lesson|topic|unit|module|part)\s*\d*\s*[:.\-]\s*)",
            "",
            lines[0].strip(),
            flags=re.IGNORECASE,
        ).rstrip(":").strip().lower()
        if len(lines) == 1 and (
            first_clean.rstrip(":").lower() in ((spec.chapter or "").strip().lower(), (spec.title or "").strip().lower())
            or cleaned_hd in ((spec.chapter or "").strip().lower(), (spec.title or "").strip().lower())
        ):
            continue

        if re.match(
            r"^(?:practice\s+time|daily\s+mental\s+practice|multiplication\s+practice|division\s+practice|practice\s*:?|final\s+(?:assessment|revision\s+test)|exercises?|section\s+[a-z]\b|part\s+[a-z]\b)",
            first_clean,
            re.IGNORECASE,
        ):
            in_practice = True
            in_answers = False
            continue

        # Capture standalone numbered "Problem N:" or "Step N:" blocks as boxed workbook cards
        if re.match(r"^(?:problem|step)\s+\d+\s*[:.\-]", first_clean, re.IGNORECASE):
            practice_items.append(_clean_md(" ".join(lines)))
            continue

        m_ans = ans_re.match(lines[0])
        if m_ans:
            in_answers = True
            in_practice = False
            rest = _clean_md(m_ans.group(1))
            if rest:
                answers_lines.append(rest)
            for extra in lines[1:]:
                answers_lines.append(_clean_md(extra))
            continue

        if in_answers:
            # Stop collecting into Answers once a new Problem / Example / Section / Step begins
            if re.match(r"^(?:problem|example|section|part|practice|step)\s+\d*\s*[:.\-]?", first_clean, re.IGNORECASE):
                in_answers = False
            else:
                for ln in lines:
                    answers_lines.append(_clean_md(ln))
                continue

        if all("|" in ln for ln in lines) and len(lines) >= 2:
            rows = [
                [_clean_md(c) for c in ln.strip("|").split("|")]
                for ln in lines
                if not set(ln.replace("|", "").strip()).issubset({"-", ":", " "})
            ]
            if rows:
                tables.append(rows)
            continue

        if in_practice:
            for ln in lines:
                cleaned_ln = _clean_md(ln)
                if not cleaned_ln or re.match(r"^#+\s*", ln):
                    continue
                if re.match(r"^(?:solve|answer|complete|read|write|find|calculate)\s+(?:the\s+following|each|these)\b.*:?$", cleaned_ln, re.IGNORECASE):
                    continue
                practice_items.append(cleaned_ln)
            continue

        if any(re.match(r"^(?:Q\s*\d*[.:)]?|Question\s*\d*[.:)]?|\d+[.)])\s+", ln, re.IGNORECASE) for ln in lines) and "?" in blk:
            q_line = _clean_md(lines[0])
            a_line = next((_clean_md(ln) for ln in lines[1:] if re.match(r"^(?:Ans|Answer)\s*[:.]", ln, re.IGNORECASE)), "")
            qa_pairs.append({"question": q_line, "answer": a_line})
            continue

        # Highlight "Remember..." / "Important Rule..." / "Step 1:" callouts
        if re.match(r"^(?:remember|important\s+rule|tip|note)\b", first_clean, re.IGNORECASE):
            cleaned_callout = _clean_md(" ".join(lines))
            cleaned_callout = re.sub(
                r"^(?:remember|important\s+rule|tip|note)\s*[:\-–—]\s*",
                "",
                cleaned_callout,
                flags=re.IGNORECASE,
            ).strip()
            if cleaned_callout:
                rule_callouts.append(cleaned_callout)
            continue

        # Only treat genuine short Term: Definition pairs as definitions (never Book Features / Answers / Illustration)
        if (
            len(lines) == 1
            and ":" in first_clean
            and 1 <= len(first_clean.split(":")[0].split()) <= 4
            and len(first_clean) <= 140
            and not re.match(r"^(?:book features|student name|school name|academic year|answers?|illustration|example|step\s*\d|final answer|ones|tens|hundreds|thousands)", first_clean, re.IGNORECASE)
        ):
            term, defn = first_clean.split(":", 1)
            if defn.strip() and not defn.strip().startswith("_"):
                definitions.append({"term": term.strip(), "definition": defn.strip()})
                continue

        if math_re.search(first_clean) and len(lines) <= 4 and not first_clean.endswith("."):
            math_exprs.append(_clean_md(" | ".join(lines) if len(lines) > 1 else lines[0]))
            continue

        paragraphs.append(_clean_md(blk))

    if not paragraphs and not qa_pairs and not practice_items and not math_exprs and not tables and not definitions:
        paragraphs = [_clean_md(b) for b in blocks if not ill_re.match(b)]

    out: Dict[str, Any] = {
        "heading": _clean_md(spec.title),
        "paragraphs": paragraphs,
        "math_expressions": math_exprs,
        "tables": tables,
        "qa_pairs": qa_pairs,
        "practice_items": practice_items,
        "answers_text": "  •  ".join(answers_lines) if answers_lines else "",
        "rule_callout": " ".join(rule_callouts) if rule_callouts else "",
        "definitions": definitions,
        "vocabulary": definitions[:4],
        "_provider": "user_content_preserved",
    }
    if illustration_briefs:
        out["illustration_prompt"] = illustration_briefs[0]
    return out


async def generate_page_content(
    book: BookProject,
    analysis: SourceAnalysis,
    spec: OutlinePageSpec,
    previous_pages_content: List[Dict[str, Any]] | None = None,
    source_text: str = "",
) -> Dict[str, Any]:
    """
    Generates structured educational content_data for a single page spec,
    grounded directly in the user's supplied script/documents and exact JSON schema.
    """
    if "copyright" in (spec.title or "").lower():
        from datetime import datetime
        year = datetime.now().year
        author = book.config.author or "Author"
        publisher = book.config.publisher or author
        return _attach_layout_metadata({
            "heading": spec.title or "Copyright",
            "paragraphs": [
                f"{book.config.title} — Copyright © {year} {publisher}. All rights reserved.",
                f"Written by {author}. No part of this publication may be reproduced or distributed without prior written permission.",
            ],
            "generated_by": "deterministic_copyright",
        }, book, spec)
    from app.services.book.planner import is_user_content_mode
    from app.services.design.themes import get_subject_meta

    user_mode = is_user_content_mode(book)
    sub_meta = get_subject_meta(book.config.subject)

    scoped_excerpt = (getattr(spec, "source_excerpt", None) or "").strip()
    if not scoped_excerpt and spec.chapter:
        from app.services.book.planner import split_script_sections

        sections = split_script_sections(source_text or book.script_text or "")
        ch_low = spec.chapter.strip().lower()
        for sec in sections:
            if sec["title"].strip().lower() in ch_low or ch_low in sec["title"].strip().lower():
                scoped_excerpt = sec["text"]
                break
    from app.services.book.planner import _strip_teacher_answer_key
    scoped_excerpt = _strip_teacher_answer_key(scoped_excerpt).strip()

    # Mode A & Mode B both run through the AI so uploaded scripts are preserved AND enriched
    # with kid-friendly examples, callouts, structured exercises, and full-page balance.

    grade_num_str = "".join(ch for ch in (book.config.grade or "") if ch.isdigit())
    grade_num = int(grade_num_str) if grade_num_str else 3
    voice_instruction = (
        "Write in a WARM, PLAYFUL, KID-FRIENDLY voice with simple concrete examples."
        if grade_num <= 5
        else "Write in an ENGAGING, CLEAR, AGE-APPROPRIATE educational voice with worked examples and conceptual rigor."
        if grade_num <= 8
        else "Write in a RIGOROUS, ACADEMICALLY ACCURATE textbook voice appropriate for secondary/high-school learners, including clear definitions, formulas, and worked examples."
    )

    schema_hint = SCHEMA_HINTS.get(
        spec.page_type.value,
        '{"heading": str, "paragraphs": [3-4 rich educational paragraphs (180-240 words total)]}',
    )
    subj_low = (book.config.subject or "").lower()
    is_lang = any(k in subj_low for k in ("english", "grammar", "phonics", "handwriting", "tamil", "hindi", "lang", "literacy", "reading", "writing"))
    is_math = any(k in subj_low for k in ("math", "abacus", "arith", "algebra", "geom", "number", "calc"))
    if is_lang:
        writing_rule = "For writing/dictation practice, use 4-line red/blue handwriting bands: <div class=\"write-lines\"><span></span><span></span></div>."
    elif is_math:
        writing_rule = "NEVER use 4-line cursive English handwriting lines in Maths/Abacus! Use <div class=\"wb-draw-box\">Show your working</div> or short inline <span class=\"wb-blank\"></span> answer boxes (if <div class=\"write-lines\"> is used, it renders as a square math grid)."
    else:
        writing_rule = "NEVER use 4-line cursive English handwriting lines! Use plain ruled lines (<div class=\"write-lines\"><span></span><span></span></div> renders cleanly as single ruled lines) or <div class=\"wb-draw-box\">Draw / Write</div>."

    system_prompt = (
        f"You are an expert educational textbook author specializing in {book.config.subject} for {book.config.grade}. "
        f"{voice_instruction} Subject focus: {sub_meta['diagram_focus']}.\n"
        "CRITICAL RULES:\n"
        "1. Write directly for the student, never teacher lesson-plan logistics or meta-jargon.\n"
        "2. For MCQs, activities, and revision, test and summarize ACTUAL subject concepts accurately.\n"
        "3. Verify all facts and arithmetic; use proper mathematical symbols (≠, ×, ÷, −).\n"
        "4. Preserve any supplied numerical values, formulas, and exercises accurately without alteration.\n"
        "5. PRINTABLE STUDENT WORKBOOK RULES (reference quality — applies to ALL subjects):\n"
        "   - CRITICAL DISTINCTION: On Fill-in-the-blank / Build / Solve tasks, leave student blanks empty (NEVER print 'egg - an', 'Answer:', or computed solutions). BUT on 'Spot the Error' / 'Fix the Mistake' / 'True or False' / 'Compare' / 'Order' tasks, ALWAYS keep the exact given wrong statement, numbers, and sentences from the source VERBATIM — NEVER replace the given wrong value with ____!\n"
        "   - ZERO TEACHER CARDS: NEVER render a card titled 'Teacher's Notes', 'Teacher Note', or 'Answer Key' inside custom_html! Put ALL read-aloud scripts, dictation words, and teacher/parent guidance inside 'teacher_tip' ONLY.\n"
        "   - WHITE CARDS ONLY: ALWAYS style every top-level card with `background:#FFFFFF;border-left:5.5px solid #COLOR;` — NEVER emit solid dark/colored card backgrounds (`background:#E11D48`, `#F59E0B`, `#0D9488`, `#2563EB`)!\n"
        "   - SOURCE FIDELITY & NO SKIPPED DATA: Preserve EVERY table (e.g. English/Tamil/Hindi vocabulary, Science data tables, Social timelines, 'Let us find out' readiness tables), EVERY numbered Scene & Exercise verbatim starting from Exercise 1 (NEVER invent replacement exercises, NEVER skip Exercise 1/2/3/6/10/Mental Maths/Scene 5!), EVERY sub-item AND its exact given prompt values (e.g. keep actual numbers in 'Build and Write' — NEVER emit empty '1. Number: ____'; keep Spike Abacus 1, 2, 3!), keep continuous exercise badge numbering matching the source (e.g. 10, never restart at 1!), EVERY matching list (render 2-column .wb-match-row pairs — never empty boxes!), and NEVER print sorted answers inside 'Try to put ... in ascending/descending order:' prompts!\n"
        "   - CONCISE CARDS (NO CLIPPING): Keep bullet lists to max 6 bullets per card (convert 8-10 row ranges like 51-100 into a compact 2-column table — never a 10-bullet wall!). Keep at most 2-3 balanced cards per page (max 3 on Project/draw-box pages so bottom cards and awning rows NEVER clip off A4).\n"
        "   - NEVER PRE-SORT ORDER/STAIRCASE BLANKS: When an activity asks students to order numbers/words (ascending, descending, staircase, timeline), leave ALL answer blanks empty (`<span class=\"wb-blank\"></span>`) and put the unsorted list FIRST with `<div class=\"write-lines write-lines-plain\">` BELOW it — NEVER print the sorted answer values inside the blanks!\n"
        "   - Keep titles short, unique, clear, and kid-friendly (NEVER 'Part X of Y', NEVER ALL-CAPS duplicate headings).\n"
        "   - ALWAYS number exercises using <ol><li>...</li></ol> (or bullets using <ul><li>...</li></ul>) — NEVER leave bare unnumbered <p> rows or duplicate '1.' numbering!\n"
        "   - ZERO EMOJI COUNTING STACKS: NEVER use repeated dot/circle emojis (🔴🔴🔴..., 🔵🔵...) or single emojis (💐 = 10 flowers, 🥚 = bead, 📿 = bracelet) to represent countable groups or tens/ones! Use exact SVG shortcodes instead.\n"
        "   - QUESTION NUMBER LINES: Mark ONLY the starting number on a question number line (e.g. 'Start at 15, hop forward 3' -> [[numberline:15:20:15]], NEVER :18!).\n"
        "   - MULTILINGUAL UNICODE INTEGRITY: When writing Tamil, Hindi, Sanskrit, or any non-Latin words in tables or lists, ALWAYS write clean, correctly spelled, properly spaced Unicode words — fix garbled ligatures/missing spaces from PDF extraction (never glued strings or dotted-circle vowel signs!).\n"
        "   - ALWAYS emit rich 'custom_html' for every explanation page — NEVER leave custom_html blank or dump raw JSON dicts inside 'practice_items'!\n"
        "   - SCRIPT-ONLY ACTIVITIES & PROPER WORKSPACE (ALL subjects): Create ONLY activities that come from (or directly reinforce) the Assigned Section Source Material — NEVER invent off-topic tasks! Match workspace strictly to the task and give students REAL room on paper to complete it (keep only 1-2 cards on pages with large drawing/writing tasks, max 3 for short drills): big drawing / diagram / map / rangoli / craft sketch -> <div class=\"wb-draw-box wb-draw-box-lg\">Draw here</div> (46mm tall); medium sketch -> <div class=\"wb-draw-box\">Draw here</div> (28mm tall); arithmetic column working -> <div class=\"write-lines\"><span></span><span></span></div> (7mm Maths grid); English/Language handwriting or dictation -> 4-line red/blue band; sentence/explanation answers in ANY subject -> <div class=\"write-lines write-lines-plain\"><span></span><span></span></div> (add extra <span></span> lines for multi-sentence answers!).\n"
        "   - 'Circle the correct answer' MCQs -> use <span class=\"wb-radio\"></span> circles (NOT square checkboxes). Discussion / 'What / Why / How' questions -> ALWAYS use <div class=\"write-lines write-lines-plain\"><span></span><span></span></div> BELOW the question (NOT tiny inline <span class=\"wb-blank\"></span> blanks and NOT square math graph paper!).\n"
        "   - KEEP PAGES BREATHABLE (max 3 concise cards per page — NEVER merge Card 4 inside Card 3 as plain <p>, and NEVER squeeze 10+ single-column rows onto 1 page so font size stays full 12pt!). For 6+ short dictation/phonics words, ALWAYS lay them out in a 2- or 3-column grid.\n"
        f"   - WRITING SPACE RULE: {writing_rule}\n"
        "   - Match every activity to its proper visual layout AND INCLUDE MATCHING UNICODE EMOJIS ON EVERY CONCRETE PICTURE/WORD/EXERCISE: numbered picture-tick pairs with 👂 icon + matching emojis, cream .wb-tile-grid tiles with large matching emojis/SVGs (NEVER bare text lists of concrete words like Elephant, Ice cream, Orange, Umbrella!), <div class=\"wb-story-box\"><span class=\"wb-story-text\">...</span> 🐇</div> (ALWAYS wrap text inside .wb-story-text!), <div class=\"wb-order-row\"><div class=\"wb-order-tile\"><div>🐇</div><span class=\"wb-num-box\"></span></div>...</div> for picture sequencing, .wb-match-row dot matching with wide center gap, .wb-blank fill-ins with matching noun emoji beside each item, .wb-odd-strip 4-item row with icons, and .wb-2col self-check (NO 'True' before 'I can...'!) + friend/family corner.\n"
        "   - NEVER emit <input>, <textarea>, double bullets, or mismatched emojis (use 🥚 raw egg NOT 🍳 fried egg).\n"
        "   - For True/False items, ALWAYS print explicit 'True' and 'False' labels beside checkboxes — never bare checkboxes, and ALWAYS include the full statement sentence before the checkboxes! Keep multi-digit numbers together ('53', never '5 3').\n"
        "   - NEVER emit blank-only list items (like <li><span class=\"wb-blank\"></span></li>) — every blank MUST sit next to a real word, sentence, or picture! If the source excerpt only contains answer keys or lacks full prompts, write clean age-appropriate practice questions for the chapter topic instead of empty blanks.\n"
        "   - MAX 3 concise cards per page (never 5 cards!) so nothing ever clips off the bottom of an A4 page.\n"
        "   - For illustration_prompt: describe ONLY concrete characters, animals, nature, or everyday objects on a plain soft background (e.g. 'smiling young boy flying a yellow propeller plane through soft white clouds'). NEVER mention text, letters, numbers, chalkboards, signs, banners, books, titles, covers, Grade, Unit, or Part!\n"
        "6. STORY / CONVERSATION PAGES: Do NOT write long narrative story paragraphs. Present the scene as short character conversation turns in 'dialogue' (each turn: speaker name + 1 short spoken line + friendly face/person/animal emoji ONLY — never symbol/number emojis).\n"
        "7. DETERMINISTIC VISUAL SHORTCODES & AI IMAGE PLACEMENT (choose accurately — 100% exact counts & fixed sizes):\n"
        "   - Whenever a page teaches or mentions a spike abacus / T-O beads -> MUST emit [[abacus:T:O]] (e.g. [[abacus:4:3]]) or [[abacus:blank:34]] for draw-the-beads.\n"
        "   - Whenever a page mentions bracelets/bundles of 10 + loose beads -> MUST emit [[beads:T:O]] (e.g. [[beads:5:1]]).\n"
        "   - Whenever a page mentions a number line or hopping forward/backward -> MUST emit [[numberline:start:end:mark]] (e.g. [[numberline:68:76:72]]).\n"
        "   - Whenever a page mentions a number chart, skip-count grid, or missing numbers -> MUST emit [[hundredchart:start:end:blank1,blank2]] (e.g. [[hundredchart:1:30:3,6,9,12]]).\n"
        "   - Whenever a page teaches skip counting hops -> MUST emit [[skipcount:step:start:count]] (e.g. [[skipcount:2:2:6]]).\n"
        "   - Whenever a page teaches comparing two numbers (<, >, =) -> MUST emit [[compare:left:right]] (e.g. [[compare:53:49]]).\n"
        "   - Whenever a page teaches counting up to 10 -> MAY emit [[tenframe:n]] (e.g. [[tenframe:7]]).\n"
        "   - Whenever a language page teaches word sequence / articles / phonics train -> MUST emit [[wordtrain:item1|item2|item3|item4]].\n"
        "   - Use [[image]] inside a specific card ONLY when visual_type='scene_illustration' and illustration_placement='card'. NEVER request AI raster images for countable dot grids, cinema seat counts, math/abacus values, or drill tables where exact SVG shortcodes belong.\n"
        f"For page_type='{spec.page_type.value}', you MUST return valid JSON matching this exact schema:\n{schema_hint}"
    )
    budgets = compute_budgets_for_page_type(
        spec.page_type,
        body_font_pt=book.config.body_font_size,
        slot_size="md",
        grade=book.config.grade,
        age_group=book.config.age_group,
    )
    budget_text = format_budget_prompt(budgets)
    bible_block = ""
    if analysis.book_bible:
        bb = analysis.book_bible
        char_str = "; ".join(f"{c.get('name', '')}: {c.get('description', '')}" for c in (bb.characters or []))
        bible_block = (
            f"BOOK BIBLE (follow across all pages):\n"
            f"- Tone: {bb.tone}\n"
            f"- Reading Level: {bb.reading_level}\n"
            f"- Core Vocabulary: {', '.join(bb.vocabulary_list[:12])}\n"
            f"- Recurring Characters: {char_str or 'None'}\n"
        )
    source_excerpt = (scoped_excerpt or source_text or book.script_text or book.prompt_text or "").strip()[:6000]
    scope_rule = ""
    if spec.chapter and spec.chapter.lower() not in ("cover", "front matter", "back cover", "lesson"):
        scope_rule = (
            f"STRICT SECTION SCOPE: This page belongs exclusively to '{spec.chapter}' ({spec.title}). "
            "Write ONLY about the events, characters, and concepts of this specific section/scene. "
            "Do NOT mix in or summarize other stories or unrelated sections.\n"
        )
    user_prompt = (
        f"Book: {book.config.title} | Subject: {book.config.subject} | Age: {book.config.age_group} | "
        f"Grade: {book.config.grade} | Language: {book.config.language}\n"
        f"Chapter/Story: {spec.chapter} | Page {spec.page_number} ({spec.page_type.value}): {spec.title}\n"
        f"Page Goal: {spec.content_description}\n"
        f"{scope_rule}"
        f"{bible_block}"
        f"{budget_text}\n"
        f"Learning Objectives: {analysis.learning_objectives}\n"
        f"Key Facts: {analysis.important_facts}\n"
        f"Vocabulary: {analysis.vocabulary}\n\n"
        f"Assigned Section Source Material:\n{source_excerpt}"
    )

    ai_json, provider_used = await ai_service.generate_json_with_fallback(
        user_prompt,
        system_prompt=system_prompt,
        preferred=book.config.ai_provider,
        book_id=book.book_id,
    )
    if ai_json and isinstance(ai_json, dict) and len(ai_json) >= 2:
        ai_json["_provider"] = provider_used
        ai_json = _normalize_ai_content(spec.page_type, ai_json, spec)
        # Ensure diagram branches are populated if diagram exists or on diagram pages
        diag = ai_json.get("diagram")
        if isinstance(diag, dict) or spec.page_type in (PageType.SCIENTIFIC_DIAGRAM, PageType.PROCESS_DIAGRAM):
            if not isinstance(diag, dict):
                diag = {"center": spec.title, "branches": []}
            branches = diag.get("branches") or []
            has_items = any(isinstance(b, dict) and len(b.get("items") or []) > 0 for b in branches)
            if not has_items:
                vocab_items = [
                    {"label": str(v.get("term", ""))[:30], "detail": str(v.get("definition", ""))[:105]}
                    for v in (ai_json.get("vocabulary") or analysis.vocabulary or [])[:4]
                    if isinstance(v, dict) and v.get("term")
                ]
                fact_items = [
                    {"label": f"Key Point {i + 1}", "detail": str(f)[:105]}
                    for i, f in enumerate((analysis.important_facts or [])[:4])
                ]
                pool = vocab_items or fact_items or [
                    {"label": spec.title[:28], "detail": (spec.content_description or "Core concept summary.")[:105]},
                    {"label": "Practice & Apply", "detail": "Apply this rule using examples and step-by-step exercises."},
                ]
                mid = max(1, len(pool) // 2)
                diag["branches"] = [
                    {"group": "Key Concepts", "items": pool[:mid]},
                    {"group": "Applications & Rules", "items": pool[mid:] or pool[:1]},
                ]
            ai_json["diagram"] = diag
        # Ensure word_search always has a valid 10x10 letter grid
        if spec.page_type == PageType.WORD_SEARCH and not ai_json.get("grid"):
            ai_json["grid"] = _build_word_search_grid(ai_json.get("words") or [])

        # Phase 4: Grade-level readability check ONLY in Prompt-Based Mode B (never rewrite Mode A user content)
        allowed_vocab = (analysis.book_bible.vocabulary_list if analysis.book_bible else []) + [
            v.get("term", "") for v in (analysis.vocabulary or []) if isinstance(v, dict)
        ]
        if not user_mode and isinstance(ai_json.get("paragraphs"), list):
            ai_json["paragraphs"] = [
                await rewrite_for_grade_level(
                    str(p),
                    grade=book.config.grade,
                    age_group=book.config.age_group,
                    book_id=book.book_id,
                    preferred_provider=book.config.ai_provider,
                    allowed_vocab=allowed_vocab,
                )
                for p in ai_json["paragraphs"]
            ]
        if not user_mode and isinstance(ai_json.get("welcome_text"), str) and ai_json["welcome_text"].strip():
            ai_json["welcome_text"] = await rewrite_for_grade_level(
                ai_json["welcome_text"],
                grade=book.config.grade,
                age_group=book.config.age_group,
                book_id=book.book_id,
                preferred_provider=book.config.ai_provider,
                allowed_vocab=allowed_vocab,
            )

        # Phase 4: Independent solve pass for MCQ / math answers
        if isinstance(ai_json.get("questions"), list) and ai_json["questions"]:
            ai_json["questions"] = await verify_mcq_answers(
                ai_json["questions"],
                book_id=book.book_id,
                preferred_provider=book.config.ai_provider,
            )

        # Ensure answer_key / revision pages always stay synchronized with actual quiz/matching pages
        if spec.page_type in (PageType.REVISION, PageType.ANSWER_KEY) and previous_pages_content:
            ai_json["answer_key"] = _extract_answer_key(previous_pages_content)
        return _attach_layout_metadata(ai_json, book, spec)

    return _attach_layout_metadata(_local_page_content(book, analysis, spec, previous_pages_content or []), book, spec)


def _build_word_search_grid(words: List[str], size: int = 10) -> List[List[str]]:
    import random

    rng = random.Random(42)
    grid = [[rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(size)] for _ in range(size)]
    for row_idx, raw_w in enumerate(words[:size]):
        w = "".join(ch for ch in str(raw_w).upper() if ch.isalpha())[:size]
        if not w:
            continue
        col_start = (row_idx * 2) % max(1, (size - len(w) + 1))
        for c_off, ch in enumerate(w):
            grid[row_idx][col_start + c_off] = ch
    return grid


def _extract_answer_key(pages_content: List[Dict[str, Any]]) -> Dict[str, Any]:
    mcq_answers: List[Dict[str, str]] = []
    matching_answers: List[Dict[str, str]] = []
    other_answers: List[Dict[str, str]] = []

    letters = ["A", "B", "C", "D"]
    for p in pages_content:
        for idx, q in enumerate(p.get("questions", []), start=1):
            c_idx = int(q.get("correct_index", 0))
            opts = q.get("options", [])
            ans_text = opts[c_idx] if 0 <= c_idx < len(opts) else ""
            mcq_answers.append(
                {
                    "question_num": str(idx),
                    "answer": f"{letters[c_idx % 4]}) {ans_text}",
                }
            )
        for pair in p.get("answer_mapping", []):
            matching_answers.append(
                {
                    "left": str(pair.get("left", "")),
                    "right": str(pair.get("right", "")),
                }
            )
        for item in p.get("items", []):
            if isinstance(item, dict) and item.get("answer") is not None:
                other_answers.append(
                    {"item": str(item.get("prompt", "")), "answer": str(item.get("answer", ""))}
                )
        for item in p.get("blanks", []):
            other_answers.append(
                {"item": str(item.get("prompt", "")), "answer": str(item.get("answer", ""))}
            )
    return {
        "mcq": mcq_answers,
        "matching": matching_answers,
        "other": other_answers,
    }


def _local_page_content(
    book: BookProject,
    analysis: SourceAnalysis,
    spec: OutlinePageSpec,
    previous_pages_content: List[Dict[str, Any]],
) -> Dict[str, Any]:
    topic = analysis.main_topic or book.config.title
    is_env = "environment" in (topic + " " + book.config.title).lower()
    pt = spec.page_type

    if pt == PageType.COVER:
        return {
            "title": book.config.title,
            "subtitle": book.config.subtitle or f"A Fun {book.config.grade} Educational Workbook",
            "badge": f"Ages {book.config.age_group}  •  {book.config.subject}",
            "author": book.config.author,
            "publisher": book.config.publisher,
            "illustration_kind": "environment_cover" if is_env else "general_cover",
        }

    if pt in (PageType.INTRODUCTION, PageType.LEARNING_OBJECTIVES, PageType.PREFACE):
        return {
            "heading": spec.title,
            "welcome_text": (
                f"Welcome to {book.config.title}! In this workbook, you will explore "
                f"{topic} through clear explanations, colorful diagrams, a fun story, "
                "and hands-on activities."
            ),
            "objectives": analysis.learning_objectives
            or [
                f"Discover key ideas about {topic}.",
                "Practice new words and science facts.",
                "Complete fun quizzes and matching games.",
            ],
            "tip_box": "Read each page carefully, look closely at the pictures, and try every activity!",
            "illustration_kind": "nature_park" if is_env else "learning_spark",
        }

    if pt == PageType.EXPLANATION:
        if is_env:
            return {
                "heading": spec.title,
                "paragraphs": [
                    "The environment is everything around us! It includes the air we breathe, the water we drink, the soil under our feet, and all the plants and animals that share our planet.",
                    "Our environment gives us food, fresh air, clean water, and shelter. When we take care of trees, rivers, and wildlife, we keep our Earth healthy and happy for everyone.",
                ],
                "did_you_know": "One large tree can produce enough oxygen for up to four people every single day!",
                "vocabulary": analysis.vocabulary[:3],
                "illustration_kind": "what_is_environment",
            }
        return {
            "heading": spec.title,
            "paragraphs": [
                f"{topic} helps us understand how the world around us works. "
                + (analysis.important_facts[0] if analysis.important_facts else ""),
                analysis.important_facts[1]
                if len(analysis.important_facts) > 1
                else f"By observing examples in everyday life, we can learn more about {topic}.",
            ],
            "did_you_know": analysis.important_facts[-1]
            if analysis.important_facts
            else f"Learning {topic} builds strong thinking skills!",
            "vocabulary": analysis.vocabulary[:3],
            "illustration_kind": "general_concept",
        }

    if pt in (PageType.SCIENTIFIC_DIAGRAM, PageType.PROCESS_DIAGRAM):
        if is_env:
            return {
                "heading": spec.title,
                "intro": "Our environment is made of two main parts that work together every day:",
                "diagram": {
                    "kind": "environment_components",
                    "center": "Our Environment",
                    "branches": [
                        {
                            "group": "Living Things (Biotic)",
                            "color": "#1B7F5C",
                            "items": [
                                {"label": "Plants & Trees", "detail": "Make food & oxygen"},
                                {"label": "Animals & Birds", "detail": "Move, grow & eat"},
                                {"label": "People", "detail": "Care for nature"},
                            ],
                        },
                        {
                            "group": "Non-Living Things (Abiotic)",
                            "color": "#0284C7",
                            "items": [
                                {"label": "Sunlight", "detail": "Gives warmth & light"},
                                {"label": "Air", "detail": "Helps us breathe"},
                                {"label": "Water & Soil", "detail": "Helps plants grow"},
                            ],
                        },
                    ],
                },
                "takeaway": "Living things need non-living things like sunlight, air, water, and soil to survive!",
            }
        return {
            "heading": spec.title,
            "intro": f"Here is how the main parts of {topic} connect together:",
            "diagram": {
                "kind": "concept_map",
                "center": topic,
                "branches": [
                    {
                        "group": "Core Ideas",
                        "color": book.config.primary_color,
                        "items": [
                            {"label": c, "detail": "Key concept"}
                            for c in (analysis.key_concepts[:3] or ["Concept 1", "Concept 2", "Concept 3"])
                        ],
                    },
                    {
                        "group": "Applications",
                        "color": book.config.secondary_color,
                        "items": [
                            {"label": s, "detail": "Explore"}
                            for s in (analysis.subtopics[:3] or ["Observe", "Practice", "Review"])
                        ],
                    },
                ],
            },
            "takeaway": f"Every part of {topic} plays an important role.",
        }

    if pt == PageType.STORY:
        excerpt = (getattr(spec, "source_excerpt", None) or "").strip()
        if excerpt:
            lines = [ln.strip() for ln in excerpt.splitlines() if ln.strip()]
            turns = [{"speaker": f"Speaker {i}", "line": ln, "emoji": "💬"} for i, ln in enumerate(lines[:6], start=1)]
            return {
                "heading": spec.title,
                "characters": analysis.characters or [],
                "dialogue": turns,
                "paragraphs": lines[:6] or [excerpt],
                "moral": "",
                "illustration_kind": "story_scene",
            }
        char_a = analysis.characters[0] if analysis.characters else "Boy"
        char_b = analysis.characters[1] if len(analysis.characters) > 1 else "Friend"
        dialogue = [
            {"speaker": char_a, "line": f"Let us look closely at {topic} today!", "emoji": "😊"},
            {"speaker": char_b, "line": f"Yes! What do we notice first about {topic}?", "emoji": "🤔"},
            {"speaker": char_a, "line": "I can say it in one short sentence. Now it is your turn!", "emoji": "💬"},
        ]
        return {
            "heading": spec.title,
            "characters": [char_a, char_b],
            "dialogue": dialogue,
            "paragraphs": [f'{d["speaker"]}: "{d["line"]}"' for d in dialogue],
            "moral": "",
            "illustration_kind": "story_scene",
        }

    if pt in (PageType.MCQ, PageType.QUIZ, PageType.ASSESSMENT):
        if is_env:
            questions = [
                {
                    "question": "1. What is the environment?",
                    "options": [
                        "Only tall buildings and cars",
                        "Everything around us, including air, water, land, plants, and animals",
                        "Only outer space and stars",
                        "Only toys inside a house",
                    ],
                    "correct_index": 1,
                    "explanation": "The environment includes all living and non-living things around us.",
                },
                {
                    "question": "2. Which of these is a LIVING (biotic) part of the environment?",
                    "options": ["Sunlight", "A rock", "A green tree", "Clean water"],
                    "correct_index": 2,
                    "explanation": "Trees grow, breathe, and need water and sunlight, so they are living things.",
                },
                {
                    "question": "3. Which non-living thing helps plants make their food?",
                    "options": ["Sunlight", "Plastic", "Loud noise", "Paper"],
                    "correct_index": 0,
                    "explanation": "Plants use sunlight, water, and air to make their own food.",
                },
                {
                    "question": "4. How can Maya and other kids help protect the environment?",
                    "options": [
                        "Leave litter on the grass",
                        "Waste water from the tap",
                        "Plant trees and recycle paper",
                        "Break tree branches",
                    ],
                    "correct_index": 2,
                    "explanation": "Planting trees and recycling keep our air, land, and water clean.",
                },
            ]
        else:
            questions = [
                {
                    "question": f"1. What is the main focus of {topic}?",
                    "options": [
                        analysis.key_concepts[0] if analysis.key_concepts else "Core science",
                        "Unrelated topic",
                        "Random numbers",
                        "None of the above",
                    ],
                    "correct_index": 0,
                    "explanation": f"The book focuses on {topic}.",
                },
                {
                    "question": "Why do we observe carefully when learning?",
                    "options": [
                        "To forget facts",
                        "To understand how things work together",
                        "To skip activities",
                        "To make guesses without looking",
                    ],
                    "correct_index": 1,
                    "explanation": "Observation helps us understand real-world patterns.",
                },
                {
                    "question": f"Which habit helps you remember key ideas about {topic}?",
                    "options": [
                        "Asking questions and practicing with examples",
                        "Never reading the lesson",
                        "Ignoring diagrams and pictures",
                        "Skipping the review section",
                    ],
                    "correct_index": 0,
                    "explanation": "Practicing with examples and diagrams builds strong understanding.",
                },
                {
                    "question": f"How can you share what you learned about {topic}?",
                    "options": [
                        "Keep your notebook closed",
                        "Explain it clearly to a friend or family member",
                        "Forget the new vocabulary words",
                        "Avoid hands-on activities",
                    ],
                    "correct_index": 1,
                    "explanation": "Explaining an idea in your own words helps you master it.",
                },
            ]
        return {
            "heading": spec.title,
            "instructions": "Read each question carefully and circle the best answer (A, B, C, or D).",
            "questions": questions,
        }

    if pt in (PageType.MATCHING, PageType.COLORING):
        if is_env:
            left_items = ["1. Tree", "2. Sunlight", "3. Water", "4. Recycle Bin"]
            right_items = [
                "A. Keeps us hydrated & helps plants grow",
                "B. Gives us fresh oxygen & shade",
                "C. Turns old paper into new items",
                "D. Gives warmth and light to Earth",
            ]
            answer_mapping = [
                {"left": "1. Tree", "right": "B. Gives us fresh oxygen & shade"},
                {"left": "2. Sunlight", "right": "D. Gives warmth and light to Earth"},
                {"left": "3. Water", "right": "A. Keeps us hydrated & helps plants grow"},
                {"left": "4. Recycle Bin", "right": "C. Turns old paper into new items"},
            ]
        else:
            left_items = ["1. Observe", "2. Learn", "3. Practice", "4. Share"]
            right_items = [
                "A. Try quiz questions",
                "B. Look closely at details",
                "C. Tell friends what you discovered",
                "D. Read new facts",
            ]
            answer_mapping = [
                {"left": "1. Observe", "right": "B. Look closely at details"},
                {"left": "2. Learn", "right": "D. Read new facts"},
                {"left": "3. Practice", "right": "A. Try quiz questions"},
                {"left": "4. Share", "right": "C. Tell friends what you discovered"},
            ]
        return {
            "heading": spec.title,
            "matching_instructions": "Draw a line to match each item on the left with its correct partner on the right.",
            "left_items": left_items,
            "right_items": right_items,
            "answer_mapping": answer_mapping,
            "coloring_instructions": "Color this nature scene using your favorite crayons! Leave the sky bright and the tree leaves green.",
            "coloring_kind": "nature_coloring_scene",
        }

    if pt in (PageType.REVISION, PageType.ANSWER_KEY):
        return {
            "heading": spec.title,
            "summary_points": analysis.important_facts[:4]
            or [
                "The environment includes both living and non-living things.",
                "Plants, animals, air, water, soil, and sunlight depend on one another.",
                "We can protect nature by planting trees, saving water, and recycling.",
            ],
            "answer_key": _extract_answer_key(previous_pages_content),
        }

    return {
        "heading": spec.title,
        "paragraphs": [spec.content_description or f"Educational content about {topic}."],
    }
