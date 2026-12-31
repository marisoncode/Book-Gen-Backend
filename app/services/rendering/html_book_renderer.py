from __future__ import annotations

import base64
import html
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.schemas.book import BlockType, BookProject, ContentBlock, PageData, PageType
from app.services.book.migration import group_toc_entries, migrate_page_to_blocks
from app.services.design.themes import (
    default_typography_dict,
    get_grade_min_body_pt,
    resolve_design_tokens,
    resolve_logo_position,
)
from app.services.design.border_generator import build_border_inner_svg, get_border_safe_padding_mm


def _clean_student_label(val: Any) -> str:
    """Removes internal script-reference markers ('Part 1:', '— Part 1 of 3', '(Story)', 'Reading Page —') from student-facing UI."""
    s = str(val or "").strip()
    s = re.sub(r"^(?:PAGE|PART|SECTION|MODULE)\s+\d+\s*[–—\-:]\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"^Reading\s+Page\s*[–—\-:]\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*[–—\-:]\s*Part\s+\d+(?:\s+of\s+\d+)?\s*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\((?:story|worksheet|activity|dialogue|prompting|notes?|ref(?:erence)?)\)\s*$", "", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip(" –—-:")


def _clean_cover_subtitle(raw: str) -> str:
    """Strips internal drafting annotations (e.g. '— rewritten in the NCERT flow: ... (Class 2)') from cover subtitles."""
    s = str(raw or "").strip()
    s = re.sub(r"\s*[—–\-]\s*rewritten\s+in\b.*$", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*\(\s*(?:class|grade)\s*\d+\s*\)\s*$", "", s, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", s).strip(" –—-:")


def _esc(val: Any) -> str:
    txt = str(val or "")
    # Strip raw Markdown wrappers so **bold**, *italic*, ## headings, \_\_\_ never leak onto PDF pages
    txt = txt.replace("\\_", "_")
    txt = re.sub(r"^\s*#{1,6}\s+", "", txt, flags=re.MULTILINE)
    txt = re.sub(r"\*\*(.+?)\*\*", r"\1", txt)
    txt = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"\1", txt)
    txt = re.sub(r"^\s*-{3,}\s*$", "", txt, flags=re.MULTILINE)
    return html.escape(txt, quote=True)


def _contrast_text(hex_color: str) -> str:
    h = (hex_color or "#1B7F5C").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
        return "#0F172A" if lum > 0.65 else "#FFFFFF"
    except Exception:
        return "#FFFFFF"
 

def _slot_height_px(slot_size: str, base_px: int = 210) -> int:
    if slot_size == "sm":
        return int(base_px * 0.65)
    if slot_size == "lg":
        return int(base_px * 1.45)
    if slot_size == "full":
        return int(base_px * 1.9)
    return base_px


def _is_legacy_placeholder_svg(svg_text: str) -> bool:
    return (
        '<circle cx="120" cy="160" r="65"' in svg_text
        and '<rect x="165" y="75" width="190" height="150"' in svg_text
    )


def _render_image_block(
    block: ContentBlock,
    project_dir: Optional[Path],
    base_px: int = 285,
    primary: str = "#1B7F5C",
    secondary: str = "#F59E0B",
) -> str:
    h_px = _slot_height_px(block.slot_size, base_px)
    if block.svg_markup:
        raw_svg = block.svg_markup
        if _is_legacy_placeholder_svg(raw_svg):
            from app.services.assets.svg_illustrations import build_illustration_svg
            raw_svg = build_illustration_svg("default_flow", primary_color=primary, secondary_color=secondary)
        svg = raw_svg.replace("<svg ", '<svg style="width:100%;height:100%;max-height:100%;display:block" ', 1)
        return f'<div class="media-frame" style="height:{h_px}px">{svg}</div>'
    if block.asset_path and project_dir:
        f = project_dir / block.asset_path
        if f.exists():
            ext = f.suffix.lower()
            if ext == ".svg":
                raw_svg = f.read_text(encoding="utf-8")
                if _is_legacy_placeholder_svg(raw_svg):
                    from app.services.assets.svg_illustrations import build_illustration_svg
                    raw_svg = build_illustration_svg("default_flow", primary_color=primary, secondary_color=secondary)
                svg = raw_svg.replace(
                    "<svg ", '<svg style="width:100%;height:100%;max-height:100%;display:block" ', 1
                )
                return f'<div class="media-frame" style="height:{h_px}px">{svg}</div>'
            if ext in (".png", ".jpg", ".jpeg"):
                mime = "image/png" if ext == ".png" else "image/jpeg"
                b64 = base64.b64encode(f.read_bytes()).decode("ascii")
                return (
                    f'<div class="media-frame" style="max-height:{h_px}px">'
                    f'<img src="data:{mime};base64,{b64}" alt="{_esc(block.title or "Illustration")}" '
                    f'style="width:auto;max-width:100%;height:auto;max-height:{h_px}px;object-fit:contain;border-radius:10px;display:block;" /></div>'
                )
    return ""


def _esc_keeping_wb_spans(val: Any) -> str:
    """Escapes arbitrary text while preserving safe print-ready workbook HTML spans emitted by the generator."""
    s = _esc(val)
    # Restore only safe empty/wrapper wb-* tags (zero script/style/event attributes allowed)
    s = s.replace('&lt;span class=&quot;wb-blank&quot;&gt;&lt;/span&gt;', '<span class="wb-blank"></span>')
    s = s.replace('&lt;span class=&quot;wb-chk&quot;&gt;&lt;/span&gt;', '<span class="wb-chk"></span>')
    s = s.replace('&lt;span class=&quot;wb-radio&quot;&gt;&lt;/span&gt;', '<span class="wb-radio"></span>')
    s = s.replace('&lt;span class=&quot;wb-num-box&quot;&gt;&lt;/span&gt;', '<span class="wb-num-box"></span>')
    s = s.replace('&lt;span class=&quot;wb-choice&quot;&gt;', '<span class="wb-choice">')
    s = re.sub(
        r'(<span class="wb-choice">.*?)(&lt;/span&gt;)',
        r'\1</span>',
        s,
        flags=re.DOTALL,
    )
    return s


def _parse_structured_practice_item(it: Any) -> Any:
    """Parses dict objects or stringified Python dict literals (e.g. \"{'type': 'activity', ...}\") safely."""
    if isinstance(it, dict):
        return it
    if isinstance(it, str):
        st = it.strip()
        if st.startswith("{") and st.endswith("}") and ("'type'" in st or '"type"' in st or "'question'" in st or "'statement'" in st or "'title'" in st):
            try:
                import ast
                parsed = ast.literal_eval(st)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return it


def _render_structured_practice_dict_html(d: Dict[str, Any]) -> tuple[str, str]:
    """Converts a structured practice_items dict into clean, print-ready student HTML (never raw dict repr)."""
    parts: List[str] = []
    plain_bits: List[str] = []

    title = str(d.get("title") or "").strip()
    if title:
        parts.append(f'<div style="font-weight:800;color:#1E1B4B;margin-bottom:0.8mm;">{_esc(title)}</div>')
        plain_bits.append(title)

    for key in ("instructions", "text", "prompt"):
        val = str(d.get(key) or "").strip()
        if val:
            parts.append(f'<div style="margin-bottom:0.8mm;">{_esc_keeping_wb_spans(val)}</div>')
            plain_bits.append(val)

    qs = d.get("questions")
    if isinstance(qs, list) and qs:
        lis = []
        for q in qs:
            q_str = str(q.get("question", q) if isinstance(q, dict) else q).strip()
            if q_str:
                lis.append(f'<li>{_esc_keeping_wb_spans(q_str)}</li>')
                plain_bits.append(q_str)
        if lis:
            parts.append(f'<ol style="margin:0.8mm 0;padding-left:5mm;">{"".join(lis)}</ol>')

    sub_items = d.get("items")
    if isinstance(sub_items, list) and sub_items:
        lis = []
        for si in sub_items:
            if isinstance(si, dict):
                st_txt = str(si.get("statement") or si.get("question") or si.get("prompt") or si.get("text") or "").strip()
                opts = si.get("options") if isinstance(si.get("options"), list) else []
                opt_html = ""
                if opts:
                    opt_bits = [f'<span class="wb-choice">{_esc_keeping_wb_spans(o)}</span>' for o in opts if str(o).strip()]
                    opt_html = f'<div class="wb-opt-row">{"".join(opt_bits)}</div>'
                elif "question" in si and st_txt:
                    opt_html = ' <span class="wb-blank"></span>'
                if st_txt:
                    lis.append(f'<li>{_esc_keeping_wb_spans(st_txt)}{opt_html}</li>')
                    plain_bits.append(st_txt)
            else:
                s_val = str(si or "").strip()
                if s_val:
                    lis.append(f'<li>{_esc_keeping_wb_spans(s_val)}</li>')
                    plain_bits.append(s_val)
        if lis:
            parts.append(f'<ol style="margin:0.8mm 0;padding-left:5mm;">{"".join(lis)}</ol>')

    opts_top = d.get("options")
    if isinstance(opts_top, list) and opts_top:
        opt_bits = [f'<span class="wb-choice"><span class="wb-radio"></span> {_esc_keeping_wb_spans(o)}</span>' for o in opts_top if str(o).strip()]
        if opt_bits:
            parts.append(f'<div class="wb-opt-row">{"".join(opt_bits)}</div>')

    return "".join(parts), " ".join(plain_bits)


def _render_block_html(
    block: ContentBlock,
    book: BookProject,
    all_pages: List[PageData],
    project_dir: Optional[Path],
    primary: str,
    secondary: str,
    surface: str,
    allow_image: bool = True,
) -> str:
    bt = block.block_type

    if bt == BlockType.HEADING:
        tag = "h1" if block.slot_size == "lg" else "h3"
        cls = "cover-title" if block.slot_size == "lg" else "block-heading"
        sub = _esc((block.data or {}).get("subtitle", ""))
        badge_html = f'<div class="cover-pill">{_esc(block.title)}</div>' if block.title else ""
        sub_html = f'<p class="cover-sub">{sub}</p>' if sub else ""
        return f'{badge_html}<{tag} class="{cls}">{_esc(block.text)}</{tag}>{sub_html}'

    if bt == BlockType.PARAGRAPH:
        paras = [p.strip() for p in (block.text or "").split("\n\n") if p.strip()]
        if not paras:
            return ""
        inner = "".join(f"<p>{_esc(p)}</p>" for p in paras)
        return f'<div class="prose slot-{_esc(block.slot_size)}">{inner}</div>'

    if bt == BlockType.BULLET_LIST:
        lis = "".join(f"<li>{_esc(x)}</li>" for x in (block.items or []))
        lbl = f'<div class="accent-label">{_esc(block.title)}</div>' if block.title else ""
        return f'<div class="accent-section">{lbl}<ul class="clean-list">{lis}</ul></div>'

    if bt == BlockType.NUMBERED_LIST:
        lis = "".join(f"<li>{_esc(x)}</li>" for x in (block.items or []))
        lbl = f'<div class="accent-label">{_esc(block.title)}</div>' if block.title else ""
        return f'<div class="accent-section">{lbl}<ol class="clean-list">{lis}</ol></div>'

    if bt == BlockType.IMAGE_SLOT:
        if not allow_image:
            return ""
        bpx = 280 if (block.data or {}).get("is_cover") else 255
        media = _render_image_block(block, project_dir, base_px=bpx, primary=primary, secondary=secondary)
        if not media:
            return ""
        cap = f'<div class="media-caption">{_esc(block.title)}</div>' if block.title else ""
        return f'<div class="media-wrap">{cap}{media}</div>'

    if bt == BlockType.CALLOUT:
        t_clean = str(block.title or "").strip().rstrip(":")
        body_clean = str(block.text or "").strip()
        if t_clean and body_clean.lower().startswith(t_clean.lower() + ":"):
            body_clean = body_clean[len(t_clean) + 1:].strip()
        prefix = f"<strong>{_esc(t_clean)}:</strong> " if t_clean else ""
        return f'<div class="callout">{prefix}{_esc(body_clean)}</div>'

    if bt == BlockType.TOC_LIST:
        toc_entries = group_toc_entries(all_pages)
        rows = []
        for i, (g_title, prange) in enumerate(
            [
                (t, pr) for t, pr in toc_entries
                if str(t or "").strip().lower() not in ("", "none")
                and "answer key" not in str(t or "").lower()
            ],
            start=1,
        ):
            rows.append(
                f'<div class="toc-row"><span class="toc-num">{i:02d}</span>'
                f'<span class="toc-title">{_esc(_clean_student_label(g_title) or g_title)}</span>'
                f'<span class="toc-dots"></span>'
                f'<span class="toc-page">{_esc(prange)}</span></div>'
            )
        return f'<div class="toc-list">{"".join(rows)}</div>'

    if bt == BlockType.QUIZ_MCQ:
        letters = ["A", "B", "C", "D"]
        cards = []
        for idx, q in enumerate(block.items or [], start=1):
            if not isinstance(q, dict):
                continue
            opts = "".join(f"<div>({letters[i]}) {_esc(o)}</div>" for i, o in enumerate((q.get("options") or [])[:4]))
            q_txt = re.sub(r"^\d+\.\s*", "", str(q.get("question", "")).strip())
            cards.append(
                f'<div class="mcq-item"><div class="mcq-q">{idx}. {_esc(q_txt)}</div>'
                f'<div class="mcq-opts">{opts}</div></div>'
            )
        cls = "mcq-grid-2" if len(cards) >= 2 else ""
        return f'<div class="{cls}">{"".join(cards)}</div>'

    if bt == BlockType.MATCHING:
        d = block.data or {}
        lefts = d.get("left_items") or []
        rights = d.get("right_items") or []
        rows = []
        for i in range(max(len(lefts), len(rights))):
            lt = _esc(lefts[i]) if i < len(lefts) else ""
            rt = _esc(rights[i]) if i < len(rights) else ""
            rows.append(
                f'<div class="match-left">{lt}</div>'
                f'<div class="match-dots"><span class="dot-l"></span><span class="dot-r"></span></div>'
                f'<div class="match-right">{rt}</div>'
            )
        hdr = f'<div class="block-instr">{_esc(block.title)}</div>' if block.title else ""
        return f'{hdr}<div class="match-grid">{"".join(rows)}</div>'

    if bt == BlockType.WORD_SEARCH:
        grid = (block.data or {}).get("grid") or []
        trs = "".join("<tr>" + "".join(f"<td>{_esc(ch)}</td>" for ch in row) + "</tr>" for row in grid)
        words = block.items or []
        w_html = f'<div class="callout"><strong>Word Bank:</strong> {" &nbsp;•&nbsp; ".join(_esc(w) for w in words[:12])}</div>' if words else ""
        instr = f'<div class="block-instr">{_esc(block.text)}</div>' if block.text else ""
        return f'{instr}<table class="ws-table">{trs}</table>{w_html}'

    if bt in (BlockType.FILL_BLANK, BlockType.TRUE_FALSE):
        instr = f'<div class="block-instr">{_esc(block.text)}</div>' if block.text else ""
        items_list = block.items or []
        cards = []
        for idx, it in enumerate(items_list, start=1):
            parsed = _parse_structured_practice_item(it)
            if isinstance(parsed, dict):
                body_html, plain_for_widget = _render_structured_practice_dict_html(parsed)
                if not body_html:
                    continue
                low_txt = plain_for_widget.lower()
                widget_html = ""
                if any(w in low_txt for w in ("draw ", "sketch ", "colour ", "color ", "stick beads")) and "wb-draw-box" not in body_html and "wb-blank" not in body_html:
                    widget_html = '<div class="draw-box">Draw / Show here</div>'
                elif parsed.get("type") == "discussion" or ("why " in low_txt or "how " in low_txt):
                    if "wb-blank" not in body_html and "wb-choice" not in body_html:
                        widget_html = '<div class="write-lines write-lines-plain"><span></span><span></span></div>'
                cards.append(
                    f'<div class="activity-card">'
                    f'<div class="act-head"><span class="act-num-pill">{idx}</span><div class="act-body">{body_html}</div></div>'
                    f'{widget_html}'
                    f'</div>'
                )
                continue
            raw_txt = re.sub(r"^\s*\d+\s*[.)]\s*", "", str(parsed).strip())
            if not raw_txt:
                continue
            low_txt = raw_txt.lower()
            p_txt = _esc_keeping_wb_spans(raw_txt)
            suffix = ' <span class="tf-badge">[ True / False ]</span>' if (bt == BlockType.TRUE_FALSE and "true" not in low_txt) else ""
            widget_html = ""
            if any(w in low_txt for w in ("draw ", "sketch ", "colour ", "color ")) and "____" not in raw_txt and "wb-blank" not in raw_txt:
                widget_html = '<div class="draw-box">Draw / Colour here</div>'
            elif "____" in raw_txt or any(w in low_txt for w in ("write a sentence", "dictation")):
                is_prose_q = any(w in low_txt for w in ("what happens", "why ", "how ", "explain", "describe", "one sentence"))
                wl_cls = "write-lines write-lines-plain" if is_prose_q else "write-lines"
                widget_html = f'<div class="{wl_cls}"><span></span><span></span></div>'
            elif "☐" in raw_txt or "tick" in low_txt:
                widget_html = '<div class="check-row"><span class="chk-box"></span><span>Done / Checked</span></div>'
            cards.append(
                f'<div class="activity-card">'
                f'<div class="act-head"><span class="act-num-pill">{idx}</span><span class="act-body">{p_txt}{suffix}</span></div>'
                f'{widget_html}'
                f'</div>'
            )
        if len(cards) >= 2:
            return f'{instr}<div class="activity-cards-2col">{"".join(cards)}</div>'
        return f'{instr}<div class="slot-col">{"".join(cards)}</div>'

    if bt == BlockType.SUBHEADING:
        return f'<h4 class="block-subheading">{_esc(block.text)}</h4>'

    if bt == BlockType.MATH_EXPRESSION:
        items_html = "".join(f'<div class="math-line">{_esc(x)}</div>' for x in (block.items or ([block.text] if block.text else [])))
        lbl = f'<div class="accent-label">{_esc(block.title)}</div>' if block.title else ""
        return f'<div class="math-block">{lbl}{items_html}</div>'

    if bt == BlockType.DEFINITION:
        lis = []
        for it in (block.items or []):
            if isinstance(it, dict):
                lis.append(f'<li><strong>{_esc(it.get("term", ""))}:</strong> {_esc(it.get("definition", ""))}</li>')
            else:
                lis.append(f"<li>{_esc(it)}</li>")
        lbl = f'<div class="accent-label">{_esc(block.title)}</div>' if block.title else ""
        return f'<div class="accent-section definition-box">{lbl}<ul class="clean-list">{"".join(lis)}</ul></div>'

    if bt == BlockType.TABLE:
        rows = block.items or []
        trs = "".join(
            "<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in (r if isinstance(r, list) else [r])) + "</tr>"
            for r in rows
        )
        return f'<table class="data-table edu-table">{trs}</table>'

    return ""


def _load_academy_logo_data_uri(book: BookProject, project_dir: Optional[Path]) -> str:
    """Loads custom uploaded logo or mandatory bundled MI WAY Academy logo."""
    candidates: List[Path] = []
    logo_cfg = getattr(book.config, "logo", None)
    if project_dir:
        for rel in (
            getattr(logo_cfg, "custom_logo_path", "") if logo_cfg else "",
            getattr(book.config, "footer_image_path", "") or "",
        ):
            if rel:
                candidates.append(project_dir / rel)
    # __file__ is app/services/rendering/html_book_renderer.py -> parents[2] is app/
    static_logo = Path(__file__).resolve().parents[2] / "static" / "academy-logo.png"
    legacy_static_logo = Path(__file__).resolve().parents[3] / "static" / "academy-logo.png"
    public_logo = Path(__file__).resolve().parents[4] / "frontend" / "public" / "miway-logo.png"
    candidates.extend([static_logo, legacy_static_logo, public_logo])

    for cand in candidates:
        try:
            if cand.exists() and cand.is_file():
                ext = cand.suffix.lower()
                raw = cand.read_bytes()
                if ext == ".svg":
                    return "data:image/svg+xml;base64," + base64.b64encode(raw).decode("ascii")
                mime = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
                return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")
        except Exception:
            continue

    # Crisp vector emblem fallback if PNG asset is unavailable (wide enough so text never clips)
    primary = getattr(book.config, "primary_color", "#1B7F5C") or "#1B7F5C"
    fallback_svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="176" height="40" viewBox="0 0 176 40">'
        f'<rect x="1" y="1" width="174" height="38" rx="8" fill="#FFFFFF" stroke="{primary}" stroke-width="1.5"/>'
        f'<circle cx="20" cy="20" r="10" fill="{primary}"/>'
        '<text x="20" y="24" text-anchor="middle" font-family="Arial,sans-serif" font-size="11" font-weight="bold" fill="#FFFFFF">M</text>'
        f'<text x="38" y="24" font-family="Arial,sans-serif" font-size="12" font-weight="bold" fill="{primary}">MI WAY ACADEMY</text>'
        '</svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(fallback_svg.encode("utf-8")).decode("ascii")


def _resolved_typography_map(book: BookProject, h_font: str, b_font: str, b_size: float) -> Dict[str, Dict[str, Any]]:
    """Merges granular user TypographySettings over intelligent defaults, keeping body >= grade min."""
    defaults = default_typography_dict(grade=book.config.grade, heading_font=h_font, body_font=b_font)
    min_pt = get_grade_min_body_pt(book.config.grade, book.config.age_group)
    defaults["body"]["font_size"] = max(min_pt, b_size)
    defaults["paragraph"]["font_size"] = max(min_pt, b_size)

    user_typo = getattr(book.config, "typography", None)
    if user_typo is None:
        return defaults
    user_dict = user_typo.model_dump(exclude_none=True) if hasattr(user_typo, "model_dump") else (user_typo if isinstance(user_typo, dict) else {})
    merged: Dict[str, Dict[str, Any]] = {}
    for key, base_vals in defaults.items():
        grp = dict(base_vals)
        override = user_dict.get(key) or {}
        if isinstance(override, dict):
            for k, v in override.items():
                if v is not None and v != "":
                    grp[k] = v
        if key in ("body", "paragraph"):
            try:
                grp["font_size"] = max(min_pt, float(grp["font_size"]))
            except Exception:
                grp["font_size"] = min_pt
        merged[key] = grp
    return merged


def _typo_css_props(grp: Dict[str, Any], *, font_scale_override: Optional[str] = None) -> str:
    fam = _esc(grp.get("font_family") or "Segoe UI")
    fs = font_scale_override if font_scale_override else f"{float(grp.get('font_size') or 11.0):g}pt"
    fw = _esc(grp.get("font_weight") or "normal")
    lh = float(grp.get("line_height") or 1.55)
    ls = float(grp.get("letter_spacing") or 0.0)
    ta = _esc(grp.get("text_align") or "left")
    return (
        f'font-family: "{fam}", "Nirmala UI", "Arial", sans-serif; '
        f"font-size: {fs}; font-weight: {fw}; line-height: {lh}; "
        f"letter-spacing: {ls:g}em; text-align: {ta};"
    )


def _build_local_font_faces(for_web_preview: bool = False) -> str:
    """Embeds local font files via @font-face (zero CDN dependency), including Fredoka, Andika, and Nirmala.ttc."""
    rules: List[str] = []
    # Check local project fonts directory first (backend/app/static/fonts & backend/assets/fonts)
    for repo_fonts in (
        Path(__file__).resolve().parents[2] / "static" / "fonts",
        Path(__file__).resolve().parents[3] / "assets" / "fonts",
    ):
        if repo_fonts.exists():
            for fp in sorted(repo_fonts.iterdir()):
                if fp.suffix.lower() not in (".ttf", ".otf", ".woff2", ".woff"):
                    continue
                stem_low = fp.stem.lower()
                src_url = f"/fonts/{fp.name}" if for_web_preview else fp.resolve().as_uri()
                if stem_low == "fredoka":
                    rules.append(
                        f'@font-face {{ font-family: "Fredoka"; src: url("{src_url}") format("truetype"); font-weight: 300 700; font-style: normal; font-display: swap; }}'
                    )
                elif stem_low == "andika-regular":
                    rules.append(
                        f'@font-face {{ font-family: "Andika"; src: url("{src_url}") format("truetype"); font-weight: 400; font-style: normal; font-display: swap; }}'
                    )
                elif stem_low == "andika-bold":
                    rules.append(
                        f'@font-face {{ font-family: "Andika"; src: url("{src_url}") format("truetype"); font-weight: 700; font-style: normal; font-display: swap; }}'
                    )
                else:
                    fam = fp.stem.replace("-", " ").replace("_", " ")
                    rules.append(
                        f'@font-face {{ font-family: "{_esc(fam)}"; src: url("{src_url}"); font-display: swap; }}'
                    )

    if not for_web_preview:
        win_fonts = Path(r"C:\Windows\Fonts")
        system_map = [
            ("Arial", win_fonts / "arial.ttf", "normal"),
            ("Arial", win_fonts / "arialbd.ttf", "bold"),
            ("Georgia", win_fonts / "georgia.ttf", "normal"),
            ("Georgia", win_fonts / "georgiab.ttf", "bold"),
            ("Nirmala UI", win_fonts / "Nirmala.ttc", "normal"),
        ]
        for fam, fp, weight in system_map:
            if fp.exists():
                rules.append(
                    f'@font-face {{ font-family: "{fam}"; src: url("{fp.as_uri()}"); font-weight: {weight}; font-display: block; }}'
                )
    return "\n    ".join(rules)


def _html_lang_code(language: str) -> str:
    lang = (language or "en").lower()
    if "tamil" in lang or lang == "ta":
        return "ta"
    if "hindi" in lang or lang == "hi":
        return "hi"
    return "en"


def _base_css(book: BookProject, bleed_mm: float = 0.0, crop_marks: bool = False, for_web_preview: bool = False) -> str:
    tokens = resolve_design_tokens(book)
    theme = tokens["theme"]
    primary = theme["primary_color"]
    secondary = theme["secondary_color"]
    accent = theme.get("accent_color", primary)
    surface = theme.get("surface_color", "#F0FDF4")
    surface_alt = theme.get("surface_alt", "#FFFBEB")
    h_font = book.config.heading_font or theme.get("heading_font", "Nunito")
    b_font = book.config.body_font or theme.get("body_font", "Nunito")

    t_scale = tokens["type_scale_pt"]
    b_size = t_scale["body"]
    h1_size = t_scale["h1"]
    h2_size = t_scale["h2"]
    line_h = tokens["line_height"]
    sec_gap = tokens["section_gap_mm"]
    margins = tokens["margins_mm"]
    m_top = margins["top"]
    m_bot = margins["bottom"]
    m_in = margins["inner"]
    m_out = margins["outer"]

    is_landscape = book.config.dimensions.orientation == "landscape"
    base_w = 297.0 if is_landscape else 210.0
    base_h = 210.0 if is_landscape else 297.0
    b = max(0.0, float(bleed_mm or 0.0))
    page_w = f"{base_w + 2 * b:g}mm"
    page_h = f"{base_h + 2 * b:g}mm"
    p_top = m_top + b
    p_bot = m_bot + b
    p_in = m_in + b
    p_out = m_out + b
    border_style_name = getattr(book.config, "border_style", None) or "rounded_double"
    border_enabled = tokens["border_enabled"] and str(border_style_name).lower() != "none"
    header_style = tokens["header_style"]
    logo_cfg = getattr(book.config, "logo", None)
    logo_enabled = bool(getattr(logo_cfg, "enabled", True))
    logo_show_interior = logo_enabled and bool(getattr(logo_cfg, "show_on_interior", True))
    logo_pos = resolve_logo_position(book)
    typo = _resolved_typography_map(book, h_font, b_font, b_size)
    safe_pad = get_border_safe_padding_mm(
        border_style_name,
        logo_position=logo_pos,
        logo_enabled=logo_show_interior,
    )
    safe_top = safe_pad["top"] + b
    safe_right = safe_pad["right"] + b
    safe_bot = safe_pad["bottom"] + b
    safe_left = safe_pad["left"] + b
    cover_pad = get_border_safe_padding_mm(
        border_style_name,
        logo_position=None,
        logo_enabled=False,
    )
    border_inner, bw, bh = build_border_inner_svg(book)
    border_bg_css = ""
    border_bg_even_css = ""
    if border_enabled and border_inner:
        svg_doc = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{base_w + 2 * b:g}mm" '
            f'height="{base_h + 2 * b:g}mm" viewBox="0 0 {bw} {bh}" preserveAspectRatio="none">'
            f'{border_inner}</svg>'
        )
        svg_b64 = base64.b64encode(svg_doc.encode("utf-8")).decode("ascii")
        border_bg_css = (
            f'background-image: url("data:image/svg+xml;base64,{svg_b64}"); '
            f'background-size: 100% 100%; background-repeat: no-repeat; background-position: center;'
        )
        if str(border_style_name).lower() in ("ribbon_spread", "notebook_margin"):
            # Odd pages show the outward-left corner first; even pages mirror to the right
            mirrored_doc = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{base_w + 2 * b:g}mm" '
                f'height="{base_h + 2 * b:g}mm" viewBox="0 0 {bw} {bh}" preserveAspectRatio="none">'
                f'<g transform="translate({bw}, 0) scale(-1, 1)">{border_inner}</g></svg>'
            )
            mirrored_b64 = base64.b64encode(mirrored_doc.encode("utf-8")).decode("ascii")
            border_bg_css = (
                f'background-image: url("data:image/svg+xml;base64,{mirrored_b64}"); '
                f'background-size: 100% 100%; background-repeat: no-repeat; background-position: center;'
            )
            border_bg_even_css = f'background-image: url("data:image/svg+xml;base64,{svg_b64}");'

    subj_low = (book.config.subject or "").strip().lower()
    is_language_subj = any(k in subj_low for k in ("english", "grammar", "phonics", "handwriting", "tamil", "hindi", "lang", "literacy", "reading", "writing"))
    is_math_subj = any(k in subj_low for k in ("math", "abacus", "arith", "algebra", "geom", "number", "calc"))
    if is_language_subj:
        write_lines_css = """
    .write-lines {
      position: relative;
      margin-top: 6.2mm;
      display: flex;
      flex-direction: column;
      gap: 4.4mm;
      border-top: 1.6px solid #DC2626;
      border-bottom: 1.6px solid #DC2626;
      padding: 3.4mm 0;
      background: #FFFFFF;
    }
    .write-lines::before {
      content: "Write:";
      position: absolute;
      top: -4.8mm;
      left: 0;
      font-size: 7.4pt;
      font-weight: 800;
      color: #475569;
    }
    .write-lines span {
      display: block;
      height: 0;
      border-bottom: 1.2px dashed #3B82F6;
    }"""
    elif is_math_subj:
        write_lines_css = """
    .write-lines {
      position: relative;
      margin-top: 5.5mm;
      height: 21mm;
      border: 1.5px solid #334155;
      border-radius: 6px;
      background-color: #FFFFFF;
      background-image:
        linear-gradient(to right, #93C5FD 1px, transparent 1px),
        linear-gradient(to bottom, #93C5FD 1px, transparent 1px);
      background-size: 7mm 7mm;
      padding: 0;
    }
    .write-lines::before {
      content: "Working space (1 digit per box)";
      position: absolute;
      top: -4.4mm;
      left: 0;
      font-size: 7.4pt;
      font-weight: 700;
      color: #475569;
      letter-spacing: 0.01em;
    }
    .write-lines + .write-lines {
      margin-top: 0;
      border-top: none;
      border-top-left-radius: 0;
      border-top-right-radius: 0;
      border-bottom-left-radius: 6px;
      border-bottom-right-radius: 6px;
    }
    .write-lines + .write-lines::before {
      content: none;
    }
    .write-lines span {
      display: none;
    }
    .write-lines.write-lines-plain {
      margin-top: 2.5mm !important;
      height: auto !important;
      border: 1.3px solid #CBD5E1 !important;
      border-radius: 8px !important;
      background: #FFFFFF !important;
      display: flex !important;
      flex-direction: column !important;
      gap: 7.5mm !important;
      padding: 7.8mm 4mm 3.5mm 4mm !important;
    }
    .write-lines.write-lines-plain::before {
      content: "Answer:";
      position: absolute !important;
      top: 1.2mm !important;
      left: 3.5mm !important;
      font-size: 7.6pt !important;
      line-height: 1 !important;
      font-weight: 800 !important;
      color: #475569 !important;
      letter-spacing: 0.02em !important;
    }
    .write-lines.write-lines-plain span {
      display: block !important;
      height: 0 !important;
      border-bottom: 1.35px solid #475569 !important;
    }"""
    else:
        write_lines_css = """
    .write-lines {
      position: relative;
      margin-top: 2.5mm;
      display: flex;
      flex-direction: column;
      gap: 7.5mm;
      border: 1.3px solid #CBD5E1;
      border-radius: 8px;
      background: #FFFFFF;
      padding: 7.8mm 4mm 3.5mm 4mm;
    }
    .write-lines::before {
      content: "Answer:";
      position: absolute;
      top: 1.2mm;
      left: 3.5mm;
      font-size: 7.6pt;
      line-height: 1;
      font-weight: 800;
      color: #475569;
    }
    .write-lines span {
      display: block;
      height: 0;
      border-bottom: 1.35px solid #475569;
    }"""
    header_css = (
        f"padding: 2mm 0 3mm 0; border-bottom: 2px solid {primary}; margin-bottom: {sec_gap}mm;"
        if header_style == "minimal_line"
        else f"padding: 3mm 6mm; border-radius: 999px; background: {surface}; border: 1.5px solid {primary}; margin-bottom: {sec_gap}mm;"
        if header_style == "pill"
        else f"padding: 3mm 5mm; border-radius: 8px; background: {surface}; border: 1px solid {primary}35; border-left: 5px solid {primary}; margin-bottom: {sec_gap}mm;"
    )

    font_faces = _build_local_font_faces(for_web_preview=for_web_preview)
    return f"""
    {font_faces}
    @page {{
      size: {page_w} {page_h};
      margin: 0;
    }}
    @page :left {{
      margin: 0;
    }}
    @page :right {{
      margin: 0;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      font-family: "{_esc(b_font)}", "Nirmala UI", "Arial", sans-serif;
      font-size: {tokens.get("body_font_size") or getattr(book.config, "body_font_size", None) or 11}pt;
      color: #1E293B;
      background: #FFFFFF;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
      orphans: 3;
      widows: 3;
    }}
    /* 5-level book typography scale (rem-based from root pt) */
    h1, .super-heading {{ font-family: "{_esc(h_font)}", sans-serif; font-size: 2.2rem; line-height: 1.15; }}
    h2, .heading {{ font-family: "{_esc(h_font)}", sans-serif; font-size: 1.65rem; line-height: 1.22; }}
    h3, .subheading {{ font-family: "{_esc(h_font)}", sans-serif; font-size: 1.25rem; line-height: 1.3; }}
    .note, .caption, figcaption {{ font-size: 0.82rem; line-height: 1.4; color: #475569; }}
    p, li, .prose {{
      orphans: 3;
      widows: 3;
      break-inside: avoid;
      page-break-inside: avoid;
    }}
    .book-page.is-story p,
    .book-page.is-story .prose:not(:has(.prose)) {{
      {_typo_css_props(typo["paragraph"], font_scale_override="var(--body-pt, " + str(typo["paragraph"]["font_size"]) + "pt)")}
      margin: 0 0 4.5mm 0;
      word-spacing: normal;
      background: #FFFFFF;
      border-radius: 14px;
      padding: 14px 18px;
      box-shadow: 0 4px 14px rgba(15,23,42,0.08);
      border-left: 6px solid {primary};
    }}
    /* ---- Character Conversation Cards (Story pages without paragraph walls) ---- */
    .convo-list {{
      display: flex;
      flex-direction: column;
      gap: 3.5mm;
      width: 100%;
    }}
    .convo-card {{
      display: flex;
      align-items: center;
      gap: 3.5mm;
      background: #FFFFFF;
      border-radius: 14px;
      padding: 3.5mm 4.8mm;
      box-shadow: 0 3px 12px rgba(15, 23, 42, 0.08), 0 1px 2px rgba(15, 23, 42, 0.04);
      border-left: 5.5px solid {primary};
      break-inside: avoid;
      page-break-inside: avoid;
    }}
    .convo-card:nth-child(even) {{
      flex-direction: row-reverse;
      text-align: right;
      border-left: none;
      border-right: 5.5px solid {secondary};
      background: #FEF9F2;
    }}
    .convo-avatar {{
      flex-shrink: 0;
      width: 12mm;
      height: 12mm;
      border-radius: 50%;
      background: {surface};
      border: 1.5px solid {primary}35;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18pt;
      line-height: 1;
    }}
    .convo-card:nth-child(even) .convo-avatar {{
      background: #FFF7ED;
      border-color: {secondary}55;
    }}
    .convo-body {{
      flex: 1;
      min-width: 0;
    }}
    .convo-speaker {{
      display: inline-block;
      font-size: 8.5pt;
      font-weight: 800;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: {primary};
      margin-bottom: 1mm;
    }}
    .convo-card:nth-child(even) .convo-speaker {{
      color: {secondary};
    }}
    .convo-line {{
      font-size: var(--body-pt, {float(typo["paragraph"]["font_size"]):g}pt);
      line-height: 1.48;
      font-weight: 600;
      color: #1E1B4B;
    }}
    .book-page.is-story .image-card img,
    .book-page.is-story .image-slot img {{
      max-width: 100%;
      max-height: 85mm;
      width: auto;
      height: auto;
      object-fit: contain;
      display: block;
      margin: 0 auto;
    }}
    h1, h2, h3, .page-title, .block-heading, .accent-label {{
      break-after: avoid;
      page-break-after: avoid;
    }}
    .accent-section, .callout, .media-frame, .mcq-item, .match-grid, .ws-table, .data-table, .toc-row {{
      break-inside: avoid;
      page-break-inside: avoid;
    }}
    .book-page.is-story .image-card,
    .book-page.is-story .image-slot {{
      min-height: 75mm;
      margin: 10pt 0;
      flex: 1 1 auto;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .book-page.is-continuation .page-header {{
      background: transparent;
      border: none;
      border-bottom: 1px solid {primary}25;
      border-radius: 0;
      padding: 0 0 2mm 0;
      margin-bottom: 4mm;
    }}
    .book-page.is-continuation .page-header h1,
    .book-page.is-continuation .page-header .page-title {{
      font-size: {min(22.0, float(typo["chapter_title"]["font_size"]) * 0.85):g}pt;
      text-transform: none;
      letter-spacing: 0;
      font-weight: 700;
      color: #0F172A;
    }}
    .book-page.is-story:not(.is-continuation) .page-header {{
      margin-bottom: {sec_gap}mm;
    }}
    .book-page.is-story:not(.is-continuation) .page-header .page-title {{
      font-size: {h1_size}pt;
    }}
    .book-page {{
      --body-pt: {float(typo["body"]["font_size"]):g}pt;
      --sec-gap: {sec_gap}mm;
      --line-h: {float(typo["body"]["line_height"]):g};
      width: {page_w};
      height: {page_h};
      min-height: {page_h};
      box-sizing: border-box;
      margin: 0;
      padding: {safe_top:g}mm {safe_right:g}mm {safe_bot:g}mm {safe_left:g}mm;
      position: relative;
      display: block;
      background-color: #FFFFFF;
      {border_bg_css}
      break-after: page;
      page-break-after: always;
      overflow: hidden;
    }}
    .book-page:nth-child(even) {{
      /* Mirrored recto/verso marker retained for duplex alignment compatibility */
      --page-parity: even;
      {border_bg_even_css}
    }}
    .academy-logo {{
      position: absolute;
      z-index: 6;
      display: flex;
      align-items: center;
      pointer-events: none;
      max-height: {min(10.0, float(getattr(logo_cfg, "height_mm", 9.0) if logo_cfg else 9.0)):g}mm;
      max-width: 30mm;
      background: rgba(255, 255, 255, 0.94);
      border-radius: 4px;
      padding: 0.6mm 1.2mm;
    }}
    .academy-logo img {{
      height: {min(9.0, float(getattr(logo_cfg, "height_mm", 9.0) if logo_cfg else 9.0)):g}mm;
      width: auto;
      max-width: 28mm;
      object-fit: contain;
      display: block;
    }}
    .academy-logo.pos-top_left {{ top: {10.5 + b:g}mm; left: {13.5 + b:g}mm; transform: translate({float(getattr(logo_cfg, "offset_x_mm", 0.0) if logo_cfg else 0.0):g}mm, {float(getattr(logo_cfg, "offset_y_mm", 0.0) if logo_cfg else 0.0):g}mm); }}
    .academy-logo.pos-top_right {{ top: {10.5 + b:g}mm; right: {13.5 + b:g}mm; transform: translate({float(getattr(logo_cfg, "offset_x_mm", 0.0) if logo_cfg else 0.0):g}mm, {float(getattr(logo_cfg, "offset_y_mm", 0.0) if logo_cfg else 0.0):g}mm); }}
    .academy-logo.pos-bottom_left {{ bottom: {10.0 + b:g}mm; left: {13.5 + b:g}mm; transform: translate({float(getattr(logo_cfg, "offset_x_mm", 0.0) if logo_cfg else 0.0):g}mm, {float(getattr(logo_cfg, "offset_y_mm", 0.0) if logo_cfg else 0.0):g}mm); }}
    .academy-logo.pos-bottom_right {{ bottom: {10.0 + b:g}mm; right: {13.5 + b:g}mm; transform: translate({float(getattr(logo_cfg, "offset_x_mm", 0.0) if logo_cfg else 0.0):g}mm, {float(getattr(logo_cfg, "offset_y_mm", 0.0) if logo_cfg else 0.0):g}mm); }}
    .footer-logo {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      padding-left: 3mm;
      border-left: 1px solid #CBD5E1;
      {f'transform: translate({float(getattr(logo_cfg, "offset_x_mm", 0.0) if logo_cfg else 0.0):g}mm, {float(getattr(logo_cfg, "offset_y_mm", 0.0) if logo_cfg else 0.0):g}mm);' if getattr(logo_cfg, "mode", "auto") == "manual" else ""}
    }}
    .footer-logo img {{
      height: {min(8.8, float(getattr(logo_cfg, "height_mm", 8.8) if logo_cfg else 8.8)):g}mm;
      width: auto;
      max-width: 26mm;
      object-fit: contain;
      display: block;
    }}
    .book-page-inner {{
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      width: 100%;
      height: 100%;
      box-sizing: border-box;
      min-height: 0;
      gap: 2mm;
    }}
    .book-page + .book-page {{
      break-before: page;
      page-break-before: always;
    }}
    .book-page:last-child {{ break-after: auto; page-break-after: auto; }}
    .book-page.is-cover {{
      background-color: {surface};
      padding: {cover_pad["top"] + b:g}mm {cover_pad["right"] + b:g}mm {cover_pad["bottom"] + b:g}mm {cover_pad["left"] + b:g}mm;
    }}
    .book-page.is-cover .book-page-inner > .slot-col {{
      flex: 1 1 auto;
      justify-content: space-evenly;
      gap: 6mm;
    }}
    .page-frame-svg {{
      display: none;
    }}
    .crop-marks {{
      display: {"block" if crop_marks else "none"};
      position: absolute;
      inset: {b:g}mm;
      pointer-events: none;
    }}
    .cm {{
      position: absolute;
      width: 4mm;
      height: 4mm;
    }}
    .cm-tl {{ top: -4mm; left: -4mm; border-right: 0.25mm solid #000; border-bottom: 0.25mm solid #000; }}
    .cm-tr {{ top: -4mm; right: -4mm; border-left: 0.25mm solid #000; border-bottom: 0.25mm solid #000; }}
    .cm-bl {{ bottom: -4mm; left: -4mm; border-right: 0.25mm solid #000; border-top: 0.25mm solid #000; }}
    .cm-br {{ bottom: -4mm; right: -4mm; border-left: 0.25mm solid #000; border-top: 0.25mm solid #000; }}
    .page-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4mm;
      {header_css}
      flex-shrink: 0;
    }}
    .chapter-pill {{
      display: inline-block;
      background: {secondary};
      color: {_contrast_text(secondary)};
      font-size: 8.5pt;
      font-weight: 700;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      padding: 2px 9px;
      border-radius: 999px;
      margin-bottom: 2px;
    }}
    .page-title {{
      {_typo_css_props(typo["chapter_title"])}
      color: {primary};
      margin: 0;
    }}
    .block-heading {{
      {_typo_css_props(typo["section_heading"])}
      color: {primary};
      margin: 0 0 {float(typo["section_heading"].get("paragraph_spacing_mm", 2.0)):g}mm 0;
    }}
    .block-subheading {{
      {_typo_css_props(typo["subheading"])}
      color: #0F172A;
      margin: 1mm 0 {float(typo["subheading"].get("paragraph_spacing_mm", 1.5)):g}mm 0;
    }}
    .block-instr {{
      font-weight: 700;
      color: {primary};
      font-size: {b_size}pt;
      margin-bottom: 2mm;
    }}
    .page-body {{
      flex: 1 1 auto;
      display: flex;
      flex-direction: column;
      justify-content: var(--body-justify, flex-start);
      gap: var(--sec-gap, {sec_gap}mm);
      min-height: 0;
      overflow: hidden;
    }}
    .page-body.layout-hero-top {{
      display: grid;
      grid-template-columns: 1fr;
      grid-template-rows: auto auto;
      gap: var(--sec-gap, {sec_gap}mm);
      align-content: var(--body-justify, space-evenly);
    }}
    .page-body.layout-hero-top .slot-hero {{
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      width: 100%;
    }}
    .page-body.layout-hero-top .slot-hero .media-frame {{
      max-height: 112mm;
    }}
    .page-body.layout-split-2col {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      grid-auto-rows: auto;
      gap: var(--sec-gap, {sec_gap}mm) 5.5mm;
      align-items: center;
      align-content: var(--body-justify, space-evenly);
    }}
    .page-body.layout-split-2col .slot-full {{
      grid-column: 1 / -1;
    }}
    .page-body.layout-text-focus {{
      display: flex;
      flex-direction: column;
      justify-content: var(--body-justify, space-evenly);
      gap: var(--sec-gap, {sec_gap}mm);
    }}
    .book-page.is-toc .page-body.layout-text-focus,
    .book-page.is-back-cover .page-body.layout-text-focus {{
      justify-content: flex-start;
    }}
    .page-body.layout-activity-grid {{
      display: grid;
      grid-template-columns: 1fr;
      gap: 4mm;
      align-content: var(--body-justify, space-between);
    }}
    .page-body.layout-activity-grid .slot-activity-2col {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 4mm;
      align-items: stretch;
    }}
    .activity-cards-2col {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 3.5mm;
      align-items: stretch;
    }}
    .activity-card {{
      background: #FAFCFF;
      border: 1px solid #E2E8F0;
      border-radius: 8px;
      padding: 3mm 3.5mm;
      font-size: var(--body-pt, {b_size}pt);
      line-height: 1.5;
      color: #1E293B;
    }}
    .act-num {{ font-weight: 700; color: {primary}; margin-right: 1mm; }}
    .tf-badge {{ font-weight: 700; color: {primary}; font-size: 9pt; }}
    .slot-aside-grid {{
      display: grid;
      grid-template-columns: 1fr 1.25fr;
      gap: 5mm;
      align-items: start;
    }}
    .slot-aside-grid.img-right {{
      grid-template-columns: 1.25fr 1fr;
    }}
    .slot-col {{
      display: flex;
      flex-direction: column;
      gap: 4mm;
    }}
    .prose {{
      {_typo_css_props(typo["paragraph"], font_scale_override="var(--body-pt, " + str(typo["paragraph"]["font_size"]) + "pt)")}
      line-height: var(--line-h, {float(typo["paragraph"]["line_height"]):g});
      color: #1E293B;
    }}
    .prose.slot-sm {{ font-size: {max(10.0, float(typo["paragraph"]["font_size"]) - 1.0):g}pt; }}
    .prose.slot-lg {{ font-size: {min(18.0, float(typo["paragraph"]["font_size"]) + 1.5):g}pt; }}
    .prose p {{ margin: 0 0 {float(typo["paragraph"].get("paragraph_spacing_mm", 3.2)):g}mm 0; }}
    .prose p:last-child {{ margin-bottom: 0; }}
    .math-block {{
      background: {surface};
      border: 1.5px solid {primary}45;
      border-left: 4px solid {primary};
      border-radius: 8px;
      padding: 3mm 4mm;
    }}
    .math-line {{
      {_typo_css_props(typo["math_expression"])}
      color: #0F172A;
      margin: 1mm 0;
    }}
    .definition-box li strong {{ color: {primary}; }}
    .edu-table {{ width: 100%; border-collapse: collapse; margin: 2mm 0; {_typo_css_props(typo["table"])} }}
    .edu-table td {{ padding: 2mm 3mm; border: 1px solid #CBD5E1; width: auto; height: auto; text-align: left; font-family: inherit; }}
    .edu-table tr:first-child td {{ background: {surface}; font-weight: 700; color: {primary}; }}
    .media-frame {{
      width: 100%;
      border-radius: 10px;
      overflow: hidden;
      background: transparent;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .media-caption {{
      font-size: 9.5pt;
      font-weight: 600;
      color: {primary};
      margin-bottom: 2mm;
    }}
    .accent-section {{
      border-left: 3.5px solid {primary};
      padding: 1mm 0 1mm 4mm;
    }}
    .accent-label {{
      font-family: "{_esc(h_font)}", sans-serif;
      font-size: 9.5pt;
      font-weight: 700;
      letter-spacing: 0.06em;
      text-transform: uppercase;
      color: {primary};
      margin: 0 0 2mm 0;
    }}
    .clean-list {{
      margin: 0;
      padding-left: 5mm;
      font-size: var(--body-pt, {b_size}pt);
      line-height: var(--line-h, {line_h});
    }}
    .clean-list li {{ margin-bottom: 1.5mm; }}
    .callout {{
      background: {surface_alt};
      border-left: 4px solid {secondary};
      border-radius: 6px;
      padding: 3mm 4mm;
      font-size: {max(10.0, b_size - 0.5)}pt;
      font-weight: 500;
      line-height: 1.5;
      color: #78350F;
    }}
    .toc-row {{
      display: flex;
      align-items: baseline;
      gap: 2mm;
      padding: 2.5mm 1mm;
      border-bottom: 1px solid #E2E8F0;
      font-size: {b_size}pt;
    }}
    .toc-row, .toc-title, .toc-num, .toc-page {{ font-family: inherit; }}
    .toc-num {{ font-weight: 700; color: {primary}; min-width: 7mm; }}
    .toc-title {{ font-weight: 600; color: #0F172A; }}
    .toc-dots {{ flex: 1; border-bottom: 1.5px dotted #CBD5E1; margin: 0 2mm; }}
    .toc-page {{ font-weight: 700; color: {primary}; }}
    .mcq-grid-2 {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 4mm 6mm;
    }}
    .mcq-item {{
      background: #FAFCFF;
      border: 1px solid #E2E8F0;
      border-radius: 8px;
      padding: 3mm 3.5mm;
      margin-bottom: 0;
    }}
    .mcq-q {{ font-weight: 600; font-size: {b_size}pt; line-height: 1.5; margin-bottom: 2mm; }}
    .mcq-opts {{ display: flex; flex-direction: column; gap: 1mm; padding-left: 4mm; font-size: {max(10.0, b_size - 0.5)}pt; line-height: 1.45; }}
    .match-grid {{
      display: grid;
      grid-template-columns: 1fr 9mm 1.35fr;
      gap: 3mm 2mm;
      align-items: center;
    }}
    .match-left {{
      background: {surface};
      border: 1.2px solid {primary};
      border-radius: 6px;
      padding: 2.5mm 3mm;
      font-weight: 700;
      font-size: {max(10.0, b_size - 0.5)}pt;
    }}
    .match-right {{
      background: #FEFCE8;
      border: 1.2px solid {secondary};
      border-radius: 6px;
      padding: 2.5mm 3mm;
      font-size: {max(10.0, b_size - 0.5)}pt;
      line-height: 1.4;
    }}
    .match-dots {{ display: flex; justify-content: space-between; align-items: center; }}
    .dot-l {{ width: 9px; height: 9px; border-radius: 50%; background: {primary}; }}
    .dot-r {{ width: 9px; height: 9px; border-radius: 50%; background: {secondary}; }}
    .ws-table, .data-table {{ border-collapse: collapse; margin: 0 auto; border: 2px solid {primary}; }}
    .ws-table td, .data-table td {{
      width: 30px; height: 30px; text-align: center;
      font-family: "Courier New", monospace; font-weight: 700; font-size: 12pt;
      border: 1px solid #E2E8F0;
    }}
    .book-page.is-cover .page-footer {{
      display: none;
    }}
    .cover-grade-circle {{
      position: absolute;
      top: {10 + b:g}mm;
      left: {15 + b:g}mm;
      z-index: 7;
      width: 20mm;
      height: 20mm;
      border-radius: 50%;
      background: linear-gradient(135deg, {primary} 0%, {accent} 100%);
      color: #FFFFFF;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      box-shadow: 0 4px 12px rgba(15, 23, 42, 0.18);
      border: 2.5px solid #FFFFFF;
      text-align: center;
      line-height: 1;
    }}
    .cover-grade-circle .cg-lbl {{
      font-size: 6.5pt;
      font-weight: 700;
      letter-spacing: 0.08em;
      text-transform: uppercase;
      opacity: 0.92;
    }}
    .cover-grade-circle .cg-num {{
      font-size: 16pt;
      font-weight: 800;
      margin-top: 0.5mm;
    }}
    .cover-highlights {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 2.5mm;
      margin: 2mm auto 0 auto;
    }}
    .cover-chip {{
      background: #FFFFFF;
      border: 1.5px solid {primary}44;
      color: {primary};
      font-size: 8.5pt;
      font-weight: 600;
      padding: 1.2mm 3.5mm;
      border-radius: 999px;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }}
    .cover-student-box {{
      width: 82%;
      margin: 2mm auto 0 auto;
      background: rgba(255, 255, 255, 0.92);
      border: 1.5px dashed {primary}55;
      border-radius: 10px;
      padding: 2.5mm 4mm;
      display: flex;
      justify-content: space-between;
      gap: 4mm;
      font-size: 8.5pt;
      color: #475569;
    }}
    .page-footer {{
      margin-top: 4mm;
      padding-top: 2mm;
      border-top: 1px solid #E2E8F0;
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 8.5pt;
      color: #64748B;
      flex-shrink: 0;
    }}
    .page-badge {{
      background: {primary};
      color: {_contrast_text(primary)};
      font-weight: 700;
      padding: 2px 12px;
      border-radius: 999px;
      font-size: 9pt;
    }}
    .cover-pill {{
      background: {primary};
      color: {_contrast_text(primary)};
      padding: 2.5mm 5mm;
      border-radius: 999px;
      {_typo_css_props(typo["cover_meta"])}
    }}
    .cover-title {{
      {_typo_css_props(typo["cover_title"])}
      color: {primary};
      margin: 4mm 0 2mm 0;
    }}
    .cover-sub {{ {_typo_css_props(typo["cover_subtitle"])} color: #475569; margin: 0 0 3mm 0; }}
    .cover-footer {{
      background: #FFFFFF;
      border: 1.5px solid {secondary};
      border-radius: 10px;
      padding: 3mm 5mm;
      {_typo_css_props(typo["cover_author"])}
    }}
    .page-footer {{
      margin-top: 4mm;
      padding-top: 2mm;
      border-top: 1px solid #E2E8F0;
      display: flex;
      align-items: center;
      justify-content: space-between;
      border-top: 1px solid #CBD5E1;
      padding-top: 4px;
      {_typo_css_props(typo["footer"])}
      color: #64748B;
      flex-shrink: 0;
    }}
    .page-badge {{
      background: {"transparent" if getattr(book.config, "page_number_style", "circle") == "bold" else primary};
      color: {primary if getattr(book.config, "page_number_style", "circle") == "bold" else _contrast_text(primary)};
      padding: {"0" if getattr(book.config, "page_number_style", "circle") == "bold" else ("2px 8px" if getattr(book.config, "page_number_style", "circle") == "square" else "2px 12px")};
      border-radius: {"0" if getattr(book.config, "page_number_style", "circle") == "bold" else ("6px" if getattr(book.config, "page_number_style", "circle") == "square" else "999px")};
      border: {"2px solid #1E1B4B" if getattr(book.config, "page_number_style", "circle") == "square" else "none"};
      box-shadow: {"0 2px 0 #1E1B4B" if getattr(book.config, "page_number_style", "circle") == "square" else "none"};
      font-weight: {"800" if getattr(book.config, "page_number_style", "circle") == "bold" else "700"};
      {_typo_css_props(typo["page_number"])}
    }}
    .act-num, .card-num {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: {"20px" if getattr(book.config, "activity_number_style", "square") == "bold" else "26px"};
      height: 26px;
      padding: {"0 2px" if getattr(book.config, "activity_number_style", "square") == "bold" else "0 6px"};
      flex-shrink: 0;
      margin-right: 6px;
      font-family: "Fredoka", "{_esc(h_font)}", sans-serif;
      font-size: 13.5pt;
      background: {"transparent" if getattr(book.config, "activity_number_style", "square") == "bold" else "var(--badge-clr, " + primary + ")"};
      color: {"var(--badge-clr, " + primary + ")" if getattr(book.config, "activity_number_style", "square") == "bold" else _contrast_text(primary)};
      border-radius: {"0" if getattr(book.config, "activity_number_style", "square") == "bold" else ("7px" if getattr(book.config, "activity_number_style", "square") == "square" else "999px")};
      border: {"2px solid #1E1B4B" if getattr(book.config, "activity_number_style", "square") == "square" else "none"};
      box-shadow: {"0 2px 0 #1E1B4B" if getattr(book.config, "activity_number_style", "square") == "square" else "none"};
      font-weight: {"800" if getattr(book.config, "activity_number_style", "square") == "bold" else "700"};
    }}
    img.fluent-emoji {{
      height: {max(22, int(getattr(book.config, "emoji_size", 26) or 26))}px;
      width: {max(22, int(getattr(book.config, "emoji_size", 26) or 26))}px;
      max-height: none;
      max-width: none;
      vertical-align: -0.22em;
      display: inline-block;
      object-fit: contain;
      margin: 0 3px;
    }}
    h1 img.fluent-emoji, h2 img.fluent-emoji, h3 img.fluent-emoji, h4 img.fluent-emoji, .card-title img.fluent-emoji, .act-title img.fluent-emoji, div:has(> .act-num) img.fluent-emoji {{
      height: {max(26, int(getattr(book.config, "title_emoji_size", 30) or 30))}px;
      width: {max(26, int(getattr(book.config, "title_emoji_size", 30) or 30))}px;
    }}
    /* Big, prominent reference-PDF emoji sizes inside tiles, story avatars, odd-one-out strips, and self-check ratings */
    .wb-tile img.fluent-emoji,
    .wb-odd-strip img.fluent-emoji,
    .ai-custom-page div[style*="background:#FEF9E7"] img.fluent-emoji,
    .ai-custom-page div[style*="background: #FEF9E7"] img.fluent-emoji,
    .ai-custom-page div[style*="background:#FEF7E6"] img.fluent-emoji,
    .ai-custom-page div[style*="background: #FEF7E6"] img.fluent-emoji,
    .ai-custom-page label[style*="background:#FEF9E7"] img.fluent-emoji,
    .ai-custom-page label[style*="background: #FEF9E7"] img.fluent-emoji,
    .ai-custom-page div[style*="text-align:center"] > img.fluent-emoji,
    .ai-custom-page div[style*="text-align: center"] > img.fluent-emoji {{
      height: {min(36, max(28, int(getattr(book.config, "emoji_size", 26) or 26) + 8))}px;
      width: {min(36, max(28, int(getattr(book.config, "emoji_size", 26) or 26) + 8))}px;
      margin: 2px auto;
    }}
    /* Prevent emoji-stack tiles (e.g. 10 red dots) from turning into 440px vertical towers */
    .wb-stack-row {{
      display: flex !important;
      flex-direction: row !important;
      flex-wrap: wrap !important;
      justify-content: center !important;
      align-items: center !important;
      gap: 3px !important;
      width: 100% !important;
    }}
    .wb-tile.wb-tile-stack img.fluent-emoji {{
      height: 15px !important;
      width: 15px !important;
      margin: 1px !important;
      display: inline-block !important;
    }}
    .wb-tile-grid.wb-tile-dense {{
      grid-template-columns: repeat(5, minmax(0, 1fr)) !important;
      gap: 1.4mm !important;
      margin-top: 1mm !important;
    }}
    .wb-tile-grid.wb-tile-dense .wb-tile {{
      padding: 1mm 0.8mm !important;
      font-size: 8.5pt !important;
      gap: 0.4mm !important;
    }}
    .wb-tile-grid.wb-tile-dense .wb-tile img.fluent-emoji {{
      height: 20px !important;
      width: 20px !important;
      margin: 0 auto !important;
    }}
    .convo-avatar img.fluent-emoji {{
      height: 32px;
      width: 32px;
      margin: 0;
    }}
    .wb-story-box img.fluent-emoji {{
      height: 46px;
      width: 46px;
    }}
    .wb-opt-row {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 1.2mm 5mm;
      margin-top: 1.2mm;
    }}
    .wb-compare-grid {{
      display: grid !important;
      grid-template-columns: repeat(3, minmax(0, 1fr)) !important;
      gap: 2mm 3mm !important;
      list-style-position: inside !important;
      padding-left: 0 !important;
    }}
    .wb-compare-grid li {{
      display: flex !important;
      align-items: center !important;
      gap: 2mm !important;
      margin-bottom: 0 !important;
    }}
    .wb-choice {{
      display: inline-flex;
      align-items: center;
      gap: 3px;
      white-space: nowrap;
    }}
    .ai-custom-page, .ai-custom-page p, .ai-custom-page li, .ai-custom-page td, .ai-custom-page th, .ai-custom-page label {{
      {_typo_css_props(typo["paragraph"], font_scale_override="var(--body-pt, " + str(typo["paragraph"]["font_size"]) + "pt)")}
      font-family: "{_esc(b_font)}", "Andika", "Noto Sans Tamil", "Noto Sans Devanagari", "Nirmala UI", sans-serif;
      line-height: var(--line-h, {float(typo["paragraph"]["line_height"]):g});
      color: #1E293B;
    }}
    .ai-custom-page h2, .ai-custom-page h3, .ai-custom-page h4, .ai-custom-page .card-title, .ai-custom-page .act-title {{
      {_typo_css_props(typo["section_heading"])}
      color: #1E1B4B;
    }}
    .toc-row {{
      display: flex;
      align-items: baseline;
      gap: 2mm;
      padding: 2.5mm 1mm;
      border-bottom: 1px solid #E2E8F0;
      {_typo_css_props(typo["toc"])}
    }}
    .mcq-q {{ {_typo_css_props(typo["question"])} margin-bottom: 2mm; }}
    .mcq-opts {{ display: flex; flex-direction: column; gap: 1mm; padding-left: 4mm; {_typo_css_props(typo["answer"])} }}
    .activity-card {{
      background: #FAFCFF;
      border: 1px solid #E2E8F0;
      border-radius: 8px;
      padding: 3mm 3.5mm;
      {_typo_css_props(typo["activity"])}
      color: #1E293B;
    }}
    .accent-text {{ color: {accent}; }}

    /* ---- Interactive Workbook Widgets (Draw boxes, Writing lines, Pill badges) ---- */
    .act-head {{
      display: flex;
      align-items: flex-start;
      gap: 2.2mm;
    }}
    .act-num-pill {{
      flex-shrink: 0;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 5.5mm;
      height: 5.5mm;
      padding: 0 1.4mm;
      border-radius: 6px;
      background: {primary};
      color: {_contrast_text(primary)};
      font-size: 8.5pt;
      font-weight: 700;
      line-height: 1;
      margin-top: 0.4mm;
    }}
    .act-body {{
      flex: 1 1 auto;
    }}
    .draw-box {{
      margin-top: 2.4mm;
      height: 26mm;
      border: 1.6px dashed #64748B;
      border-radius: 8px;
      background: #FFFFFF;
      display: flex;
      align-items: flex-start;
      justify-content: flex-start;
      padding: 1.8mm 3mm;
      font-size: 7.8pt;
      color: #475569;
      font-weight: 700;
    }}
    {write_lines_css}
    .check-row {{
      margin-top: 1.8mm;
      display: flex;
      align-items: center;
      gap: 2mm;
      font-size: 8.5pt;
      color: #64748B;
    }}
    .chk-box {{
      width: 4mm;
      height: 4mm;
      border: 1.5px solid {primary};
      border-radius: 3px;
      background: #FFFFFF;
      display: inline-block;
    }}
    /* ---- MIWAY Reference Workbook Widgets ---- */
    .wb-name-bar {{
      display: flex;
      align-items: baseline;
      width: 100%;
      gap: 6mm;
      padding: 1.5mm 0 1mm 0;
      margin-top: 1.2mm;
      border-top: 1.5px dashed #CBD5E1;
      font-size: 9pt;
      font-weight: 700;
      color: #1E1B4B;
    }}
    .wb-name-field {{
      display: flex;
      align-items: baseline;
      gap: 2mm;
      flex: 1.4;
    }}
    .wb-date-field {{
      display: flex;
      align-items: baseline;
      gap: 2mm;
      flex: 0.7;
    }}
    .wb-name-line {{
      flex: 1;
      border-bottom: 1.2px solid #94A3B8;
      height: 0;
    }}
    .wb-chk {{
      display: inline-block;
      width: 15px;
      height: 15px;
      min-width: 15px;
      border: 1.8px solid #334155;
      border-radius: 4px;
      background: #FFFFFF;
      vertical-align: -2.5px;
      margin: 0 5px 0 1px;
    }}
    .wb-radio {{
      display: inline-block;
      width: 14px;
      height: 14px;
      min-width: 14px;
      border: 1.8px solid #334155;
      border-radius: 50%;
      background: #FFFFFF;
      vertical-align: -2px;
      margin: 0 4px 0 1px;
    }}
    .wb-choice {{
      display: inline-flex;
      align-items: center;
      gap: 2px;
      margin: 0 4px;
      font-weight: 600;
    }}
    .wb-blank {{
      display: inline-block;
      min-width: 14mm;
      border-bottom: 1.8px solid #1E293B;
      margin: 0 3px;
      height: 0.9em;
      vertical-align: baseline;
    }}
    .wb-num-box {{
      display: inline-block;
      width: 9mm;
      height: 9mm;
      border: 1.8px solid #1E1B4B;
      border-radius: 6px;
      background: #FFFFFF;
      vertical-align: middle;
    }}
    .wb-draw-box {{
      margin-top: 2.4mm;
      min-height: 28mm;
      border: 1.6px dashed #64748B;
      border-radius: 10px;
      background: #FFFFFF;
      display: flex;
      align-items: flex-start;
      justify-content: flex-start;
      padding: 1.8mm 3.2mm;
      font-size: 8pt;
      font-weight: 700;
      color: #475569;
    }}
    .wb-draw-box.wb-draw-box-lg {{
      min-height: 46mm;
    }}
    .wb-story-box {{
      background: #FEF6EE;
      border-radius: 12px;
      padding: 3.5mm 4.5mm;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4mm;
      margin-bottom: 2mm;
      font-size: 15.5pt;
      line-height: 1.5;
      color: #1E1B4B;
    }}
    .wb-story-text {{
      flex: 1;
      min-width: 0;
      text-align: left;
    }}
    .wb-story-icon {{
      flex-shrink: 0;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .wb-order-row {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-evenly;
      align-items: center;
      gap: 3mm;
      margin-top: 2mm;
    }}
    .wb-order-tile {{
      background: #FEF7E6;
      border: 1.2px solid #FDE68A;
      border-radius: 12px;
      padding: 2.5mm 4mm;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 2mm;
      min-width: 22mm;
    }}
    .wb-order-tile img.fluent-emoji {{
      height: 36px;
      width: 36px;
      margin: 0;
    }}
    .wb-blank-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 2.2mm 4mm;
      margin-top: 1.5mm;
    }}
    .wb-blank-item {{
      display: flex;
      align-items: baseline;
      gap: 2mm;
      padding: 1.6mm 2.8mm;
      background: #FEF9F2;
      border-radius: 9px;
      border: 1px solid #FDE68A;
    }}
    .wb-item-num {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 19px;
      height: 19px;
      border-radius: 50%;
      background: {primary};
      color: {_contrast_text(primary)};
      font-size: 8.5pt;
      font-weight: 800;
      flex-shrink: 0;
      margin-right: 1px;
    }}
    .wb-word-cols-2 {{
      display: grid !important;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 1.4mm 9.5mm;
      padding-left: 6.5mm;
      margin: 1mm 0 1.4mm 0;
    }}
    .wb-word-cols-3 {{
      display: grid !important;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 1.2mm 7mm;
      padding-left: 6.5mm;
      margin: 1mm 0 1.4mm 0;
    }}
    .wb-h3-emoji img.fluent-emoji {{
      height: 26px !important;
      width: 26px !important;
      vertical-align: -5px;
      margin-right: 2px;
    }}
    .wb-tile-pic {{
      display: flex;
      justify-content: center;
      align-items: center;
      margin-bottom: 1.4mm;
    }}
    .wb-tile-pic img.fluent-emoji {{
      height: 52px !important;
      width: 52px !important;
    }}
    .wb-tile-lbl {{
      font-weight: 700;
      color: #1E1B4B;
      font-size: 11.2pt;
    }}
    .wb-emoji-strip {{
      display: flex;
      flex-wrap: wrap;
      gap: 2mm;
      margin: 1.4mm 0 2mm 0;
    }}
    .wb-emoji-chip {{
      display: inline-flex;
      align-items: center;
      gap: 1.8mm;
      padding: 1.1mm 3mm;
      border-radius: 10px;
      background: #FEF9E7;
      border: 1.2px solid #FDE68A;
      font-weight: 700;
      font-size: 10.4pt;
      color: #1E1B4B;
    }}
    .wb-emoji-chip img.fluent-emoji {{
      height: 30px !important;
      width: 30px !important;
    }}
    .wb-li-row {{
      display: inline-flex;
      align-items: center;
      justify-content: flex-start;
      gap: 3mm;
      max-width: 100%;
      vertical-align: top;
    }}
    .wb-li-emoji img.fluent-emoji {{
      height: 34px !important;
      width: 34px !important;
      vertical-align: middle;
      flex-shrink: 0;
    }}
    .wb-li-emoji-sm img.fluent-emoji {{
      height: 27px !important;
      width: 27px !important;
      vertical-align: -6px;
      margin-left: 1.8mm;
    }}
    .wb-word-cols-2 li,
    .wb-word-cols-3 li {{
      margin-bottom: 0.4mm !important;
      break-inside: avoid;
    }}
    .wb-story-compact .wb-story-box {{
      padding: 1.9mm 3.6mm;
      margin-bottom: 1.2mm;
      font-size: 11.2pt;
      line-height: 1.38;
    }}
    .wb-story-compact .wb-story-box img.fluent-emoji {{
      height: 30px;
      width: 30px;
    }}
    .wb-listen-row {{
      display: flex;
      align-items: center;
      gap: 2mm;
      margin: 1.5mm 0;
    }}
    .wb-tile-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(92px, 1fr));
      gap: 2.8mm;
      margin-top: 2mm;
    }}
    .wb-tile {{
      background: #FEF7E6;
      border-radius: 12px;
      padding: 2.5mm 2mm;
      text-align: center;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 1.2mm;
    }}
    .wb-match-row {{
      display: grid;
      grid-template-columns: 1fr 18mm 1.2fr;
      align-items: center;
      gap: 2mm;
      padding: 1.8mm 0;
    }}
    .wb-odd-strip {{
      background: #FDF2F8;
      border-radius: 12px;
      padding: 3mm 4mm;
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 3mm;
      text-align: center;
      align-items: center;
    }}
    .wb-odd-strip.wb-odd-inline {{
      display: flex;
      flex-wrap: nowrap;
      justify-content: space-evenly;
      align-items: center;
      gap: 2mm;
    }}
    .wb-odd-token {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-weight: 800;
      font-size: 13pt;
      color: #1E1B4B;
    }}
    .wb-2col {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 3.5mm;
      align-items: stretch;
    }}
    /* ---- AI Custom Page Grid & MIWAY Reference Typography Scale ---- */
    .ai-custom-page {{
      width: 100%;
      flex: 1 1 auto;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
      gap: 6.5mm;
      color: #1E293B;
      min-width: 0;
      max-width: 100%;
    }}
    .ai-custom-page p {{
      line-height: 1.56 !important;
      margin-top: 0.5mm;
      margin-bottom: 1.6mm;
    }}
    .ai-custom-page li {{
      line-height: 1.54 !important;
      margin-top: 0.4mm;
      margin-bottom: 2.0mm;
    }}
    .ai-custom-page h3 {{
      margin-bottom: 2.2mm;
    }}
    /* Ensure top-level activity cards inside AI custom HTML are crisp white (or soft_tint) with 5px left stripe & soft shadow */
    .ai-custom-page > div[style*="border-left"],
    .ai-custom-page > div.ai-card {{
      background: {primary + "10" if getattr(book.config, "card_style", "left_accent") == "soft_tint" else "#FFFFFF"} !important;
      border-left-width: 5.5px;
      box-shadow: 0 3px 12px rgba(15, 23, 42, 0.08), 0 1px 2px rgba(15, 23, 42, 0.04);
      border-radius: 14px;
      margin-bottom: 0;
      padding: 4.8mm 5.8mm !important;
      break-inside: avoid;
      page-break-inside: avoid;
      min-width: 0;
      max-width: 100%;
      overflow-wrap: break-word;
    }}
    /* Spacious balanced rhythm on 1-2 short card pages so pages look full, airy, and print-friendly (no giant empty void) */
    .ai-custom-page.is-spacious-page {{
      gap: 8mm;
      padding-top: 2mm;
    }}
    .ai-custom-page.is-spacious-page > div[style*="border-left"],
    .ai-custom-page.is-spacious-page > div.ai-card {{
      padding: 6.2mm 7mm !important;
    }}
    .ai-custom-page.is-spacious-page h3 {{
      font-size: 13.8pt !important;
      margin-bottom: 3.2mm !important;
    }}
    .ai-custom-page.is-spacious-page p {{
      line-height: 1.65 !important;
      margin-bottom: 2.6mm !important;
    }}
    .ai-custom-page.is-spacious-page li {{
      line-height: 1.62 !important;
      margin-bottom: 3.8mm !important;
    }}
    .ai-custom-page.is-spacious-page .wb-li-emoji img.fluent-emoji {{
      height: 42px !important;
      width: 42px !important;
    }}
    .ai-custom-page.is-spacious-page .wb-draw-box {{
      min-height: 42mm;
      margin-top: 3mm;
    }}
    /* Gentle breathing-room compact rhythm on dense pages (never cramped — airy card gaps, readable line-height, kid-sized writing lines) */
    .ai-custom-page.is-compact-fit {{
      gap: 3.6mm;
    }}
    .ai-custom-page.is-compact-fit > div[style*="border-left"],
    .ai-custom-page.is-compact-fit > div.ai-card {{
      padding: 2.8mm 4.4mm !important;
    }}
    .ai-custom-page.is-compact-fit p,
    .ai-custom-page.is-compact-fit li {{
      line-height: 1.42 !important;
      margin-top: 0.35mm;
      margin-bottom: 1.0mm;
    }}
    .ai-custom-page.is-compact-fit ol,
    .ai-custom-page.is-compact-fit ul {{
      margin-top: 0.6mm !important;
      margin-bottom: 0.8mm !important;
    }}
    .ai-custom-page.is-compact-fit h3 {{
      margin-bottom: 1.5mm !important;
      font-size: 12pt !important;
    }}
    .ai-custom-page.is-compact-fit .wb-draw-box {{
      min-height: 20mm;
      margin-top: 2.0mm;
    }}
    .ai-custom-page.is-compact-fit .wb-draw-box.wb-draw-box-lg {{
      min-height: 28mm;
      margin-top: 2.0mm;
    }}
    .ai-custom-page.is-compact-fit .wb-emoji-strip {{
      gap: 2.0mm;
      margin: 1.0mm 0 1.2mm 0;
    }}
    .ai-custom-page.is-compact-fit .wb-emoji-chip {{
      padding: 0.8mm 2.4mm;
      font-size: 9.8pt;
    }}
    .ai-custom-page.is-compact-fit .wb-li-emoji img.fluent-emoji {{
      height: 26px !important;
      width: 26px !important;
    }}
    .ai-custom-page.is-compact-fit .write-lines {{
      height: {"auto" if is_language_subj else ("14.5mm" if is_math_subj else "auto")};
      margin-top: {"5.8mm" if is_language_subj else ("4.6mm" if is_math_subj else "2.0mm")} !important;
      gap: {"4.2mm" if is_language_subj else "5.2mm"} !important;
      padding: {"3.0mm 0" if is_language_subj else ("0" if is_math_subj else "5.8mm 3.2mm 2.2mm 3.2mm")} !important;
    }}
    .ai-custom-page.is-compact-fit .write-lines::before {{
      top: {"-4.8mm" if is_language_subj else ("-4.4mm" if is_math_subj else "1.2mm")} !important;
    }}
    .ai-custom-page.is-compact-fit .write-lines.write-lines-plain {{
      gap: {"4.2mm" if is_language_subj else "5.2mm"} !important;
      padding: {"3.0mm 0" if is_language_subj else "5.8mm 3.2mm 2.2mm 3.2mm"} !important;
      margin-top: {"5.8mm" if is_language_subj else "1.6mm"} !important;
    }}
    .ai-custom-page.is-compact-fit .write-lines.write-lines-plain::before {{
      content: {"'Write:'" if is_language_subj else "'Answer:'"} !important;
      top: {"-5.0mm" if is_language_subj else "1.2mm"} !important;
      line-height: 1 !important;
      font-size: 7.4pt !important;
    }}
    .ai-custom-page.is-compact-fit svg[viewBox="0 0 100 98"] {{
      width: 13.5mm !important;
      height: 13.5mm !important;
    }}
    .ai-custom-page.is-compact-fit table th,
    .ai-custom-page.is-compact-fit table td {{
      padding: 0.65mm 1.5mm !important;
      line-height: 1.18 !important;
    }}
    .ai-custom-page.is-compact-fit div[style*="height:10.5mm"] {{
      height: 8.2mm !important;
      font-size: 11.5pt !important;
    }}
    .ai-custom-page.is-compact-fit div[style*="height:4.2mm;border-bottom"] {{
      height: 3.2mm !important;
    }}
    .ai-custom-page .wb-story-box {{
      padding: 2mm 3.4mm;
      margin-bottom: 1.2mm;
      font-size: 12.2pt;
      line-height: 1.38;
    }}
    .ai-custom-page .wb-story-box img.fluent-emoji {{
      height: 30px;
      width: 30px;
    }}
    .ai-custom-page .wb-draw-box {{
      min-height: 32mm;
      margin-top: 2.5mm;
      padding: 2.2mm 3.6mm;
    }}
    .ai-custom-page .wb-draw-box.wb-draw-box-lg {{
      min-height: 46mm;
    }}
    .ai-custom-page .wb-mini-tbl {{
      width: 100%;
      border-collapse: collapse;
      margin: 0;
    }}
    .ai-custom-page .wb-mini-tbl th,
    .ai-custom-page .wb-mini-tbl td {{
      padding: 0.7mm 1.5mm !important;
      font-size: 8.6pt !important;
      line-height: 1.18 !important;
      border-bottom: 1px solid #E2E8F0;
      text-align: center;
    }}
    .ai-custom-page .wb-mini-tbl th {{
      background: #F1F5F9;
      font-weight: 800;
      color: #1E1B4B;
    }}
    .convo-list.convo-compact {{
      gap: 2mm;
    }}
    .convo-list.convo-compact .convo-card {{
      padding: 2mm 3.6mm;
    }}
    .convo-list.convo-compact .convo-avatar {{
      width: 9.5mm;
      height: 9.5mm;
    }}
    .convo-list.convo-compact .convo-avatar img.fluent-emoji {{
      height: 24px;
      width: 24px;
    }}
    .convo-list.convo-compact .convo-line {{
      font-size: 12.2pt;
      line-height: 1.36;
    }}
    .slot-hero.math-story-hero .media-frame,
    .slot-hero.math-story-hero img {{
      max-height: 50mm !important;
      height: auto !important;
    }}
    .ai-custom-page [style*="border-radius:50%"],
    .ai-custom-page [style*="border-radius: 50%"] {{
      vertical-align: middle;
    }}
    .ai-custom-page h1 {{
      font-size: {float(typo["chapter_title"]["font_size"]):g}pt;
      font-weight: 800;
      line-height: 1.15;
      color: {primary};
    }}
    .ai-custom-page h2,
    .ai-custom-page h3,
    .ai-custom-page .subheading {{
      font-size: {float(typo["section_heading"]["font_size"]):g}pt;
      font-weight: {typo["section_heading"].get("font_weight", "700")};
      line-height: {float(typo["section_heading"].get("line_height", 1.25)):g};
      color: #1E1B4B;
      margin: 0 0 1.2mm 0;
      display: flex;
      align-items: center;
      flex-wrap: wrap;
      gap: 1.5mm;
    }}
    .ai-custom-page p,
    .ai-custom-page li,
    .ai-custom-page td,
    .ai-custom-page th,
    .ai-custom-page label {{
      font-size: var(--body-pt, {float(typo["paragraph"]["font_size"]):g}pt);
      font-weight: {typo["paragraph"].get("font_weight", "normal")};
      line-height: var(--line-h, {max(1.48, float(typo["paragraph"]["line_height"])):g});
      margin-top: 0;
      margin-bottom: 1.4mm;
      color: #1E293B;
      max-width: 100%;
      overflow-wrap: break-word;
    }}
    .ai-custom-page ul {{
      list-style-type: disc;
      list-style-position: outside;
      margin: 0.8mm 0 1.4mm 0;
      padding-left: 6mm;
    }}
    .ai-custom-page ol {{
      list-style-type: decimal;
      list-style-position: outside;
      margin: 0.8mm 0 1.4mm 0;
      padding-left: 6mm;
    }}
    .ai-custom-page li {{
      display: list-item;
      margin-bottom: 1.25mm;
    }}
    .ai-custom-page li::marker {{
      font-weight: 800;
      color: {primary};
    }}
    .ai-custom-page ul[style*="list-style:none"],
    .ai-custom-page ul[style*="list-style: none"],
    .ai-custom-page ol[style*="list-style:none"],
    .ai-custom-page ol[style*="list-style-type:none"],
    .ai-custom-page ol[style*="list-style-type: none"] {{
      list-style-type: none;
      padding-left: 0;
    }}
    .ai-custom-page small,
    .ai-custom-page .teacher-note {{
      font-size: 8.5pt;
      line-height: 1.35;
      color: #475569;
    }}
    .ai-custom-page .write-lines {{
      margin: {"6.2mm 0 2mm 0" if is_language_subj else ("5.5mm 0 2mm 0" if is_math_subj else "2.4mm 0 2mm 0")};
      gap: {"4.4mm" if is_language_subj else "7.5mm"};
      padding: {"3.4mm 0" if is_language_subj else ("0" if is_math_subj else "6mm 3.5mm 3mm 3.5mm")};
    }}
    .ai-custom-page table {{
      width: 100%;
      border-collapse: collapse;
      border-radius: 10px;
      overflow: hidden;
      margin: 1.5mm 0;
    }}
    .ai-custom-page table th,
    .ai-custom-page table td {{
      border-bottom: 1px solid #E2E8F0;
      padding: 1.1mm 2mm !important;
      line-height: 1.24 !important;
      vertical-align: middle;
    }}
    .ai-custom-page,
    .ai-custom-page * {{
      max-width: 100%;
      box-sizing: border-box;
      word-break: normal;
      overflow-wrap: break-word;
      font-family: inherit;
    }}
    /* Left-accent rounded white card style with crisp box-shadow & rotating colours */
    .activity-card,
    .mcq-item,
    .callout,
    .definition-box,
    .math-block {{
      box-shadow: 0 3px 10px rgba(15, 23, 42, 0.10), 0 1px 3px rgba(15, 23, 42, 0.06);
    }}
    .activity-card {{
      background: #FFFFFF;
      border: 1px solid #E2E8F0;
      border-left: 5px solid #7C3AED;
      border-radius: 14px;
    }}
    .activity-card:nth-child(6n+2) {{ border-left-color: #0D9488; }}
    .activity-card:nth-child(6n+3) {{ border-left-color: #EA580C; }}
    .activity-card:nth-child(6n+4) {{ border-left-color: #2563EB; }}
    .activity-card:nth-child(6n+5) {{ border-left-color: #E11D48; }}
    .activity-card:nth-child(6n+6) {{ border-left-color: #D97706; }}
    .ai-custom-page > div {{
      width: 100%;
    }}
    .ai-custom-page [style*="display:flex"],
    .ai-custom-page [style*="display: flex"] {{
      flex-wrap: wrap;
    }}
    .ai-custom-page .wb-char-row {{
      flex-wrap: nowrap !important;
    }}
    img.wb-char-3d,
    .ai-custom-page img.wb-char-3d {{
      background: transparent !important;
      border: none !important;
      border-radius: 0 !important;
      box-shadow: none !important;
      filter: none !important;
      object-fit: contain;
    }}
    .ai-custom-page input {{
      min-width: 16mm;
      padding: 0 2mm;
      text-align: center;
      box-sizing: border-box;
    }}
    .ai-custom-page img:not(.fluent-emoji) {{
      max-height: 46mm;
      width: auto;
      object-fit: contain;
    }}

    /* ---- Per-Book Shuffled Card Design Kits (User-selected page background preserved) ---- */
    .book-page {{ background-color: {getattr(book.config, "page_bg_color", "#FFFFFF") or "#FFFFFF"}; }}

    /* Kit 0: Sunny Playful — soft pastel tints, bold left stripes, pill headers */
    .book-page.card-kit-0 .page-header {{
      background: transparent;
      border: none;
      border-bottom: 3px solid #EA580C;
      border-radius: 0;
      box-shadow: none;
      padding: 0 0 2mm 0;
    }}
    .book-page.card-kit-0 .callout {{
      background: #FEF9C3;
      border: 1.5px dashed #EAB308;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
      color: #422006;
    }}
    .book-page.card-kit-0 .activity-card,
    .book-page.card-kit-0 .mcq-item {{
      background: #FFF1F2;
      border: 1.5px solid #FECDD3;
      border-left: 5px solid #E11D48;
      border-radius: 14px;
      box-shadow: 0 2px 5px rgba(15, 23, 42, 0.04);
    }}
    .book-page.card-kit-0 .definition-box {{
      background: #F0FDF4;
      border: 1.5px solid #86EFAC;
      border-left: 5px solid #16A34A;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-0 .math-block {{
      background: #EFF6FF;
      border: 1.5px solid #93C5FD;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-0 .accent-section {{
      background: #F8FAFC;
      border: 1px solid #CBD5E1;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
    }}

    /* Kit 1: Crisp Teal & Coral — white cards with bold rounded coloured outlines */
    .book-page.card-kit-1 .page-header {{
      background: transparent;
      border: none;
      border-bottom: 3px solid #0F766E;
      border-radius: 0;
      box-shadow: none;
      padding: 0 0 2mm 0;
    }}
    .book-page.card-kit-1 .callout {{
      background: #F0FDFA;
      border: 2px solid #14B8A6;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
      color: #134E4A;
    }}
    .book-page.card-kit-1 .activity-card,
    .book-page.card-kit-1 .mcq-item {{
      background: #FFFFFF;
      border: 2px solid #FB7185;
      border-radius: 14px;
      box-shadow: 0 2px 0 rgba(251, 113, 133, 0.16);
    }}
    .book-page.card-kit-1 .definition-box {{
      background: #FFFBEB;
      border: 2px solid #F59E0B;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-1 .math-block {{
      background: #FFFFFF;
      border: 2px solid #1E3A8A;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-1 .accent-section {{
      background: #FFFFFF;
      border: 1.5px solid #94A3B8;
      border-radius: 14px;
      padding: 3.5mm 4.5mm;
    }}

    /* Kit 2: Warm Notebook — lavender/butter/sage soft tints & dashed accents */
    .book-page.card-kit-2 .page-header {{
      background: transparent;
      border: none;
      border-bottom: 3px dashed #7C3AED;
      border-radius: 0;
      box-shadow: none;
      padding: 0 0 2mm 0;
    }}
    .book-page.card-kit-2 .callout {{
      background: #FEF3C7;
      border: 1.5px dashed #D97706;
      border-radius: 12px;
      padding: 3.5mm 4.5mm;
      color: #451A03;
    }}
    .book-page.card-kit-2 .activity-card,
    .book-page.card-kit-2 .mcq-item {{
      background: #FFFFFF;
      border: 1.5px dashed #8B5CF6;
      border-radius: 12px;
      box-shadow: 0 2px 6px rgba(124, 58, 237, 0.06);
    }}
    .book-page.card-kit-2 .definition-box {{
      background: #ECFDF5;
      border: 1.5px solid #6EE7B7;
      border-radius: 12px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-2 .math-block {{
      background: #F5F3FF;
      border: 1.5px solid #C4B5FD;
      border-radius: 12px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-2 .accent-section {{
      background: #FFFBEB;
      border: 1px solid #FDE68A;
      border-radius: 12px;
      padding: 3.5mm 4.5mm;
    }}

    /* Kit 3: Modern Studio — clean top-bar cards with subtle elevation */
    .book-page.card-kit-3 .page-header {{
      background: transparent;
      border: none;
      border-bottom: 3px solid {primary};
      border-radius: 0;
      box-shadow: none;
      padding: 0 0 2mm 0;
    }}
    .book-page.card-kit-3 .callout {{
      background: #F0F9FF;
      border: 1px solid #BAE6FD;
      border-top: 4px solid #0284C7;
      border-radius: 10px;
      padding: 3.5mm 4.5mm;
      color: #0C4A6E;
    }}
    .book-page.card-kit-3 .activity-card,
    .book-page.card-kit-3 .mcq-item {{
      background: #FFFFFF;
      border: 1px solid #E2E8F0;
      border-top: 4px solid {accent};
      border-radius: 10px;
      box-shadow: 0 3px 10px rgba(15, 23, 42, 0.05);
    }}
    .book-page.card-kit-3 .definition-box {{
      background: #FDF4FF;
      border: 1px solid #F5D0FE;
      border-top: 4px solid #A21CAF;
      border-radius: 10px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-3 .math-block {{
      background: #F8FAFC;
      border: 1px solid #CBD5E1;
      border-top: 4px solid #334155;
      border-radius: 10px;
      padding: 3.5mm 4.5mm;
    }}
    .book-page.card-kit-3 .accent-section {{
      background: #FFFFFF;
      border: 1px solid #E2E8F0;
      border-top: 3px solid {secondary};
      border-radius: 10px;
      padding: 3.5mm 4.5mm;
    }}
    {_build_card_style_css(getattr(book.config, "card_style", "left_accent"), primary, secondary)}
    """


def _build_card_style_css(card_style: str | None, primary: str, secondary: str) -> str:
    """Unified card design overrides applied last so every card type respects user selection."""
    cs = (card_style or "left_accent").strip().lower()
    if cs == "top_bar":
        cs = "left_accent"
    if cs == "left_accent":
        return ""
    sel = (
        '.ai-custom-page > div[style*="border-left"], '
        '.ai-custom-page > div[style*="border-radius"]:not(.wb-draw-box):not(.write-lines):not(.wb-tile-grid):not(.wb-story-box):not(.convo-list):not(.activity-cards-2col), '
        '.ai-custom-page > div.ai-card, '
        '.book-page .activity-card, '
        '.book-page .convo-card, '
        '.book-page .mcq-item, '
        '.book-page .callout, '
        '.book-page .definition-box, '
        '.book-page .math-block, '
        '.book-page .accent-section, '
        '.book-page.is-story p, '
        '.book-page.is-story .prose:not(:has(.prose))'
    )
    if cs == "full_border":
        return f"""
    {sel} {{
      background: #FFFFFF !important;
      border: 1.8px solid {primary} !important;
      border-radius: 12px !important;
      box-shadow: none !important;
    }}"""
    if cs == "soft_tint":
        return f"""
    {sel} {{
      background: {primary}12 !important;
      border: 1.4px solid {primary}45 !important;
      border-radius: 14px !important;
      box-shadow: none !important;
    }}"""
    if cs == "dashed":
        return f"""
    {sel} {{
      background: #FFFFFF !important;
      border: 1.8px dashed {primary} !important;
      border-radius: 12px !important;
      box-shadow: none !important;
    }}"""
    if cs == "none":
        return f"""
    {sel} {{
      background: transparent !important;
      border: none !important;
      border-top: none !important;
      border-right: none !important;
      border-bottom: none !important;
      border-left: none !important;
      border-radius: 0 !important;
      box-shadow: none !important;
      padding: 1.5mm 0.5mm !important;
    }}"""
    if cs == "divider":
        return f"""
    {sel} {{
      background: transparent !important;
      border: none !important;
      border-top: none !important;
      border-right: none !important;
      border-left: none !important;
      border-bottom: 1.3px solid #CBD5E1 !important;
      border-radius: 0 !important;
      box-shadow: none !important;
      padding: 1.8mm 0.5mm 3.4mm 0.5mm !important;
    }}"""
    if cs == "floating":
        return f"""
    {sel} {{
      background: #FFFFFF !important;
      border: none !important;
      border-top: none !important;
      border-right: none !important;
      border-bottom: none !important;
      border-left: none !important;
      border-radius: 16px !important;
      box-shadow: 0 5px 18px rgba(15, 23, 42, 0.10), 0 1px 4px rgba(15, 23, 42, 0.05) !important;
    }}"""
    if cs == "tinted_flat":
        return f"""
    {sel} {{
      background: {primary}14 !important;
      border: none !important;
      border-top: none !important;
      border-right: none !important;
      border-bottom: none !important;
      border-left: none !important;
      border-radius: 14px !important;
      box-shadow: none !important;
    }}"""
    if cs == "offset_pop":
        return f"""
    {sel} {{
      background: #FFFFFF !important;
      border: 1.8px solid #1E293B !important;
      border-radius: 12px !important;
      box-shadow: 3.5px 3.5px 0 {primary} !important;
    }}"""
    if cs == "double_outline":
        return f"""
    {sel} {{
      background: #FFFFFF !important;
      border: 3.5px double {primary} !important;
      border-radius: 10px !important;
      box-shadow: none !important;
    }}"""
    return ""


def _render_single_page_inner(
    book: BookProject,
    page: PageData,
    all_pages: List[PageData],
    project_dir: Optional[Path],
) -> str:
    migrated = migrate_page_to_blocks(page)
    tokens = resolve_design_tokens(book)
    theme = tokens["theme"]
    primary = theme["primary_color"]
    secondary = theme["secondary_color"]
    surface = theme.get("surface_color", "#F0FDF4")
    pref_layout = (
        (migrated.metadata or {}).get("preferred_layout")
        or tokens.get("preferred_layout", "auto")
    )
    layout_alias = {
        "top_visual": "hero_top",
        "image_left": "split_2col",
        "image_right": "split_2col",
        "single_column": "text_focus",
    }
    resolved_layout = layout_alias.get(str(pref_layout).lower(), str(pref_layout).lower())

    pub = (book.config.publisher or "").strip()
    if not pub or pub.lower() == "none":
        pub = (book.config.author or "").strip()
    if not pub or pub.lower() == "none":
        pub = "MI WAY Studio"

    tpl = migrated.template_id or "lesson"

    border_html = ""

    logo_cfg = getattr(book.config, "logo", None)
    logo_enabled = bool(getattr(logo_cfg, "enabled", True))
    logo_pos = resolve_logo_position(book)
    logo_uri = _load_academy_logo_data_uri(book, project_dir) if logo_enabled else ""
    show_logo_interior = bool(logo_enabled and getattr(logo_cfg, "show_on_interior", True) and logo_uri)
    interior_logo_html = (
        f'<div class="academy-logo pos-{_esc(logo_pos)}"><img src="{logo_uri}" alt="Academy Logo" /></div>'
        if (show_logo_interior and logo_pos != "footer")
        else ""
    )
    footer_logo_html = (
        f'<div class="footer-logo"><img src="{logo_uri}" alt="MI WAY Logo" /></div>'
        if (show_logo_interior and logo_pos == "footer")
        else ""
    )

    if tpl == "cover" or migrated.page_type == PageType.COVER:
        for b in migrated.blocks:
            if b.block_type == BlockType.IMAGE_SLOT:
                b.data = {**(b.data or {}), "is_cover": True}
            elif b.block_type == BlockType.HEADING and not b.title:
                b.title = f"{book.config.grade}  •  {book.config.subject}"
        rendered_blocks = [
            _render_block_html(b, book, all_pages, project_dir, primary, secondary, surface, allow_image=(tpl == "cover"))
            for b in migrated.blocks
        ]
        logo_data_uri = _load_academy_logo_data_uri(book, project_dir)
        center_logo_html = (
            f'<div style="display:flex;justify-content:center;margin-bottom:4mm;">'
            f'<img src="{logo_data_uri}" alt="MI WAY Logo" style="height:20mm;width:auto;object-fit:contain;" />'
            f'</div>'
            if logo_data_uri else ""
        )
        # Render only the cover illustration block at a compact centered size
        cover_img_html = "".join(
            _render_block_html(b, book, all_pages, project_dir, primary, secondary, surface, allow_image=(tpl == "cover"))
            for b in migrated.blocks
            if b.block_type == BlockType.IMAGE_SLOT and (b.asset_path or b.svg_markup)
        )
        sub_txt = _esc(_clean_cover_subtitle(book.config.subtitle or ""))
        if sub_txt.strip().lower() == (book.config.grade or "").strip().lower():
            sub_txt = ""
        subtitle_html = (
            f'<div style="font-size:12.5pt;font-weight:700;color:#334155;text-align:center;margin-top:1.5mm;max-width:82%;line-height:1.32;">{sub_txt}</div>'
            if sub_txt else ""
        )
        meta_parts = [p for p in [book.config.subject, book.config.grade] if p and str(p).strip()]
        if book.config.language and book.config.language.strip().lower() not in (book.config.subject or "").lower():
            meta_parts.append(book.config.language.strip())
        meta_line = " &nbsp;•&nbsp; ".join(_esc(p) for p in meta_parts)
        cards_html = (
            '<div style="display:flex;justify-content:center;gap:6mm;margin-top:3.5mm;">'
            f'<div style="background:#FFFFFF;border-radius:14px;padding:3mm 6.5mm;text-align:center;box-shadow:0 3px 10px rgba(15,23,42,0.10);min-width:44mm;">'
            f'<div style="font-size:13.5pt;font-weight:800;color:{primary};">Concept</div>'
            f'<div style="font-size:8.5pt;font-weight:700;color:#334155;">LESSONS</div>'
            f'<div style="font-size:7.8pt;color:#64748B;">guided learning</div></div>'
            f'<div style="background:#FFFFFF;border-radius:14px;padding:3mm 6.5mm;text-align:center;box-shadow:0 3px 10px rgba(15,23,42,0.10);min-width:44mm;">'
            f'<div style="font-size:13.5pt;font-weight:800;color:{secondary};">Practice</div>'
            f'<div style="font-size:8.5pt;font-weight:700;color:#334155;">ACTIVITIES</div>'
            f'<div style="font-size:7.8pt;color:#64748B;">exercises &amp; check</div></div>'
            '</div>'
        )
        student_lines_html = (
            '<div style="width:74%;margin:4.5mm auto 0 auto;display:flex;flex-direction:column;gap:3.2mm;font-size:10.5pt;font-weight:700;color:#1E293B;">'
            '<div style="display:flex;align-items:baseline;gap:3mm;"><span>My name</span><span style="flex:1;border-bottom:1.5px solid #1E293B;"></span></div>'
            '<div style="display:flex;align-items:baseline;gap:3mm;"><span>My class</span><span style="flex:1;border-bottom:1.5px solid #1E293B;"></span></div>'
            '</div>'
        )
        return f"""
        <section class="book-page is-cover">
          {border_html}
          <div class="book-page-inner" style="justify-content:center;align-items:center;text-align:center;gap:2.5mm;padding-bottom:18mm;box-sizing:border-box;">
            {center_logo_html}
            <div style="font-size:11pt;font-weight:700;color:{secondary};letter-spacing:0.03em;">{meta_line}</div>
            <h1 style="font-size:31pt;font-weight:800;color:{primary};line-height:1.14;margin:1.5mm 0 0 0;text-align:center;">{_esc(book.config.title)}</h1>
            {subtitle_html}
            <div class="cover-img-box" style="display:flex;justify-content:center;align-items:center;margin:3mm auto 0 auto;max-height:78mm;overflow:hidden;">{cover_img_html}</div>
            {cards_html}
            {student_lines_html}
          </div>
        </section>
        """

    _raw_chapter_clean = _clean_student_label(migrated.chapter or ("Back Matter" if tpl == "back_cover" else "Lesson"))
    chapter_label = _esc((_raw_chapter_clean or "Lesson").upper())
    _raw_heading = _clean_student_label((migrated.content_data or {}).get("heading") or migrated.title)
    if tpl == "toc" or migrated.page_type == PageType.TABLE_OF_CONTENTS:
        if not any(k in _raw_heading.lower() for k in ("content", "inside", "index")):
            _raw_heading = "What's Inside?"
    page_heading = _esc(_raw_heading or migrated.title)
    pg_num_raw = migrated.display_page_number
    if pg_num_raw is None:
        pg_num_raw = "" if migrated.page_type in (PageType.COVER, PageType.TABLE_OF_CONTENTS) else str(migrated.page_number)
    pg_num = _esc(pg_num_raw)
    badge_html = f'<span class="page-badge">{pg_num}</span>' if pg_num else ""

    subj_low = (book.config.subject or "").strip().lower()
    if any(k in subj_low for k in ("math", "abacus")):
        _skills = ["Count", "Model", "Solve", "Check"]
        _skill_colors = ["#2563EB", "#0D9488", "#EA580C", "#7C3AED"]
    elif any(k in subj_low for k in ("science", "evs", "bio", "phys", "chem")):
        _skills = ["Observe", "Explore", "Test", "Explain"]
        _skill_colors = ["#16A34A", "#0284C7", "#D97706", "#7C3AED"]
    elif any(k in subj_low for k in ("aptitude", "reason", "logic")):
        _skills = ["Notice", "Think", "Match", "Solve"]
        _skill_colors = ["#7C3AED", "#E11D48", "#0D9488", "#2563EB"]
    elif any(k in subj_low for k in ("history", "geo", "social")):
        _skills = ["Read", "Map", "Connect", "Reflect"]
        _skill_colors = ["#D97706", "#0D9488", "#2563EB", "#E11D48"]
    elif any(k in subj_low for k in ("english", "tamil", "lang", "hindi")):
        _skills = ["Listen", "Read", "Speak", "Write"]
        _skill_colors = ["#E11D48", "#2563EB", "#D97706", "#16A34A"]
    else:
        _skills = ["Learn", "Try", "Think", "Check"]
        _skill_colors = ["#2563EB", "#0D9488", "#EA580C", "#7C3AED"]

    _active_idx = (migrated.page_number or 0) % len(_skills)
    _pills_html = "".join(
        f'<span style="display:inline-flex;align-items:center;justify-content:center;padding:0.8mm 2.2mm;'
        f'border-radius:999px;font-size:7.5pt;font-weight:700;'
        f'border:1.2px solid {_skill_colors[i]};'
        f'background:{_skill_colors[i] if i == _active_idx else "#FFFFFF"};'
        f'color:{"#FFFFFF" if i == _active_idx else _skill_colors[i]};">{sk}</span>'
        for i, sk in enumerate(_skills)
    )
    _is_lesson_hdr = tpl not in ("cover", "toc", "back_cover")
    _chap_pill = (
        f'<div style="display:inline-block;background:{secondary};color:{_contrast_text(secondary)};'
        f'font-size:7.8pt;font-weight:800;letter-spacing:0.06em;text-transform:uppercase;'
        f'padding:0.8mm 2.8mm;border-radius:999px;margin-bottom:1.2mm;">{chapter_label}</div>'
        if (_is_lesson_hdr and chapter_label and chapter_label != "NONE" and _raw_chapter_clean.strip().lower() != _raw_heading.strip().lower()) else ""
    )
    _name_date_row = (
        '<div class="wb-name-bar">'
        '<div class="wb-name-field"><span>Name</span><span class="wb-name-line"></span></div>'
        '<div class="wb-date-field"><span>Date</span><span class="wb-name-line"></span></div>'
        '</div>'
        if _is_lesson_hdr else ""
    )
    _hdr_badge_txt = " • ".join(p for p in [book.config.subject, book.config.grade] if p and p.strip())
    _right_strip = (
        render_habit_pencil_strip_svg(
            page_number=migrated.page_number or 1,
            subject=book.config.subject,
            primary=primary,
            secondary=secondary,
            strip_style=getattr(book.config, "header_strip_style", "auto") or "auto",
            book_id=book.book_id or "",
        )
        if _is_lesson_hdr else ""
    )
    _i_can_txt = str((migrated.content_data or {}).get("i_can") or "").strip()
    _i_can_html = (
        f'<div style="display:flex;align-items:center;gap:1.8mm;margin-top:0.8mm;font-size:9pt;font-weight:700;color:#1E1B4B;">'
        f'<span style="background:{secondary};color:{_contrast_text(secondary)};font-size:7pt;font-weight:800;'
        f'padding:0.4mm 2mm;border-radius:999px;flex-shrink:0;">I can</span>'
        f'<span>{_esc(_i_can_txt)}</span></div>'
        if (_is_lesson_hdr and _i_can_txt) else ""
    )
    header_html = f"""
    <header class="page-header" style="display:flex;flex-direction:column;align-items:stretch;gap:0.5mm;">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:4mm;width:100%;">
        <div style="min-width:0;flex:1;">
          {_chap_pill}
          <h2 class="page-title" style="margin:0;">{page_heading}</h2>
          {_i_can_html}
        </div>
        {_right_strip}
      </div>
      {_name_date_row}
    </header>
    """
    cd = migrated.content_data or {}
    footer_note_raw = str(getattr(migrated, "teacher_tip", "") or cd.get("teacher_tip") or "").strip()
    if not footer_note_raw and tpl not in ("cover", "toc", "back_cover"):
        _clean_tip_title = _clean_student_label(migrated.title) or migrated.title
        footer_note_raw = (
            f"Guide the learner step by step through '{_clean_tip_title}'. Read prompts aloud once, then let the child try independently."
        )
    footer_note_raw = re.sub(r"\s*[–—\-]\s*Part\s+\d+\s+of\s+\d+", "", footer_note_raw, flags=re.IGNORECASE).strip()
    _footer_typo = _resolved_typography_map(
        book,
        book.config.heading_font or theme.get("heading_font", "Nunito"),
        book.config.body_font or theme.get("body_font", "Nunito"),
        float(tokens["type_scale_pt"]["body"]),
    )["footer"]
    footer_note_html = (
        f'<div style="font-size:{float(_footer_typo["font_size"]):g}pt;font-weight:{_esc(_footer_typo.get("font_weight", "normal"))};color:#334155;line-height:{float(_footer_typo.get("line_height", 1.35)):g};">'
        f'<strong style="color:{secondary};">Teacher note</strong>&nbsp; {_esc(footer_note_raw)}'
        f'</div>'
        if (footer_note_raw and tpl not in ("cover", "toc", "back_cover")) else ""
    )
    _unit_footer_txt = _esc(book.config.title) + (
        f" &nbsp;·&nbsp; {_esc(_raw_chapter_clean)}"
        if (_raw_chapter_clean and _raw_chapter_clean.strip().lower() not in ("none", "lesson")) else ""
    )
    _real_life_txt = str((migrated.content_data or {}).get("real_life") or "").strip()
    _habit_strip_html = ""
    if _is_lesson_hdr and _real_life_txt:
        _h_list = [
            ("H1", "I am in charge", "#DC2626"),
            ("H2", "Have a plan", "#DB2777"),
            ("H3", "Work first, then play", "#B45309"),
            ("H4", "Everyone can win", "#0F766E"),
            ("H5", "Listen before you talk", "#7C3AED"),
            ("H6", "Together is better", "#16A34A"),
            ("H7", "Balance feels best", "#1D4ED8"),
        ]
        _hc, _hl, _hclr = _h_list[max(0, (migrated.page_number or 1) - 1) % len(_h_list)]
        _h_faces = (
            '<span style="display:inline-flex;align-items:center;gap:1.5mm;vertical-align:middle;">'
            '<svg width="11" height="11" viewBox="0 0 16 16" aria-label="happy"><circle cx="8" cy="8" r="7" fill="#FEF08A" stroke="#1E1B4B" stroke-width="1.3"/><circle cx="5.7" cy="6.3" r="0.9" fill="#1E1B4B"/><circle cx="10.3" cy="6.3" r="0.9" fill="#1E1B4B"/><path d="M4.8 9.8 Q8 12.6 11.2 9.8" fill="none" stroke="#1E1B4B" stroke-width="1.3" stroke-linecap="round"/></svg>'
            '<svg width="11" height="11" viewBox="0 0 16 16" aria-label="okay"><circle cx="8" cy="8" r="7" fill="#E2E8F0" stroke="#1E1B4B" stroke-width="1.3"/><circle cx="5.7" cy="6.3" r="0.9" fill="#1E1B4B"/><circle cx="10.3" cy="6.3" r="0.9" fill="#1E1B4B"/><line x1="5.2" y1="10.3" x2="10.8" y2="10.3" stroke="#1E1B4B" stroke-width="1.3" stroke-linecap="round"/></svg>'
            '<svg width="11" height="11" viewBox="0 0 16 16" aria-label="sad"><circle cx="8" cy="8" r="7" fill="#FECACA" stroke="#1E1B4B" stroke-width="1.3"/><circle cx="5.7" cy="6.3" r="0.9" fill="#1E1B4B"/><circle cx="10.3" cy="6.3" r="0.9" fill="#1E1B4B"/><path d="M5 11.3 Q8 8.8 11 11.3" fill="none" stroke="#1E1B4B" stroke-width="1.3" stroke-linecap="round"/></svg>'
            '</span>'
        )
        _habit_strip_html = (
            f'<div style="display:flex;align-items:center;justify-content:space-between;gap:2.5mm;'
            f'border:1.2px solid #1E1B4B;border-radius:999px;background:#FFFFFF;padding:1.1mm 3mm;margin-bottom:1.2mm;">'
            f'<div style="display:flex;align-items:center;gap:1.8mm;min-width:0;flex:1;font-size:7.6pt;color:#1E1B4B;">'
            f'<span style="width:5mm;height:5mm;border-radius:50%;background:{_hclr};color:#FFFFFF;font-size:6.5pt;'
            f'font-weight:800;display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;">{_hc}</span>'
            f'<strong style="color:{_hclr};white-space:nowrap;">{_hl}</strong>'
            f'<span style="background:#1E1B4B;color:#FFFFFF;font-size:6.2pt;font-weight:700;padding:0.3mm 1.6mm;'
            f'border-radius:999px;white-space:nowrap;">Real life</span>'
            f'<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{_esc(_real_life_txt)}</span>'
            f'</div>'
            f'<span style="display:inline-flex;align-items:center;gap:1.8mm;font-size:7pt;font-weight:700;color:#475569;white-space:nowrap;flex-shrink:0;">How did I do? {_h_faces}</span>'
            f'</div>'
        )
    if tpl in ("cover", "toc", "back_cover"):
        _toc_logo_html = (
            f'<div style="display:inline-flex;align-items:center;padding-right:3mm;border-right:1px solid #CBD5E1;margin-right:3mm;">'
            f'<img src="{logo_uri}" alt="MI WAY Logo" style="height:8.2mm;width:auto;max-width:25mm;object-fit:contain;display:block;" /></div>'
            if (show_logo_interior and logo_pos == "footer")
            else ""
        )
        footer_html = f"""
    <footer class="page-footer">
      <div style="display:flex;align-items:center;min-width:0;">{_toc_logo_html}<span style="font-size:8pt;color:#64748B;">{_unit_footer_txt}</span></div>
      {badge_html}
    </footer>
    """
    else:
        footer_html = f"""
    <footer class="page-footer" style="flex-direction:column;align-items:stretch;gap:1.3mm;border-top:2px solid #1E1B4B;padding-top:2mm;margin-top:2mm;">
      {_habit_strip_html}
      <div style="display:flex;align-items:center;gap:3mm;width:100%;">
        {badge_html}
        <div style="flex:1;min-width:0;">{footer_note_html}</div>
        {footer_logo_html}
      </div>
      <div style="text-align:center;font-size:7pt;color:#94A3B8;letter-spacing:0.02em;">{_unit_footer_txt}</div>
    </footer>
    """

    header_blocks = [b for b in migrated.blocks if b.slot == "header"]
    aside_blocks = [b for b in migrated.blocks if b.slot == "aside"]
    main_blocks = [b for b in migrated.blocks if b.slot not in ("header", "aside", "footer")]
    footer_blocks = [b for b in migrated.blocks if b.slot == "footer"]
    _page_has_diagram = any(
        b.block_type == BlockType.IMAGE_SLOT and (b.svg_markup or (b.asset_path and "diagrams/" in str(b.asset_path)))
        for b in aside_blocks
    )
    _page_visual_type = str((migrated.content_data or {}).get("visual_type") or "").strip().lower()
    _page_ill_place = str((migrated.content_data or {}).get("illustration_placement") or "top").strip().lower()
    _allow_aside_img = bool(
        tpl in ("cover", "story", "introduction", "coloring")
        or migrated.page_type in (PageType.COVER, PageType.STORY, PageType.INTRODUCTION, PageType.COLORING, PageType.SCIENTIFIC_DIAGRAM, PageType.PROCESS_DIAGRAM)
        or _page_has_diagram
        or _page_visual_type in ("scene_illustration", "diagram")
    )

    def _join(blks: List[ContentBlock], *, force_allow_img: Optional[bool] = None) -> str:
        allow_flag = _allow_aside_img if force_allow_img is None else force_allow_img
        return "".join(
            _render_block_html(b, book, all_pages, project_dir, primary, secondary, surface, allow_image=allow_flag)
            for b in blks
        )

    body_sections: List[str] = []
    if header_blocks:
        body_sections.append(f'<div class="slot-col">{_join(header_blocks)}</div>')

    aside_html = _join(aside_blocks)
    main_html = _join(main_blocks)

    if resolved_layout not in ("hero_top", "split_2col", "text_focus", "activity_grid"):
        if migrated.page_type in (
            PageType.MCQ, PageType.QUIZ, PageType.ASSESSMENT, PageType.MATCHING,
            PageType.FILL_BLANKS, PageType.TRUE_FALSE, PageType.WORD_SEARCH, PageType.PUZZLE,
        ):
            resolved_layout = "activity_grid"
        elif migrated.page_type in (PageType.COLORING, PageType.DRAWING, PageType.SCIENTIFIC_DIAGRAM, PageType.PROCESS_DIAGRAM):
            resolved_layout = "hero_top"
        elif aside_html.strip() and migrated.page_number % 2 == 1:
            resolved_layout = "split_2col"
        elif aside_html.strip():
            resolved_layout = "hero_top"
        else:
            resolved_layout = "text_focus"

    # Fall back gracefully if split_2col / hero_top was picked but no aside image exists
    if resolved_layout in ("split_2col", "hero_top") and not aside_html.strip():
        resolved_layout = "text_focus"

    if resolved_layout == "split_2col":
        # Split multi-paragraph/multi-block content across CSS Grid:
        # Row 1: 2 columns (Illustration + opening paragraphs)
        # Row 2: full-width merged span (slot-full) for remaining paragraphs / lists
        row1_blocks: List[ContentBlock] = []
        row2_blocks: List[ContentBlock] = []
        if main_blocks:
            first_blk = main_blocks[0]
            if first_blk.block_type == BlockType.PARAGRAPH:
                paras = [p.strip() for p in (first_blk.text or "").split("\n\n") if p.strip()]
                if len(paras) >= 3:
                    split_at = min(2, max(1, len(paras) // 2))
                    row1_blocks.append(first_blk.model_copy(update={"text": "\n\n".join(paras[:split_at])}))
                    row2_blocks.append(first_blk.model_copy(update={"block_id": f"{first_blk.block_id}_r2", "text": "\n\n".join(paras[split_at:])}))
                    row2_blocks.extend(main_blocks[1:])
                elif len(main_blocks) >= 2:
                    row1_blocks.append(first_blk)
                    row2_blocks.extend(main_blocks[1:])
                else:
                    row1_blocks.extend(main_blocks)
            elif len(main_blocks) >= 2:
                row1_blocks.append(first_blk)
                row2_blocks.extend(main_blocks[1:])
            else:
                row1_blocks.extend(main_blocks)

        row1_main_html = _join(row1_blocks)
        row2_main_html = _join(row2_blocks)
        img_right = (pref_layout == "image_right") or (pref_layout != "image_left" and migrated.page_number % 4 == 3)
        if img_right:
            body_sections.append(f'<div class="slot-col">{row1_main_html}</div>')
            body_sections.append(f'<div class="slot-col">{aside_html}</div>')
        else:
            body_sections.append(f'<div class="slot-col">{aside_html}</div>')
            body_sections.append(f'<div class="slot-col">{row1_main_html}</div>')
        if row2_main_html.strip():
            body_sections.append(f'<div class="slot-col slot-full">{row2_main_html}</div>')
        if header_blocks:
            body_sections[0] = f'<div class="slot-col slot-full">{_join(header_blocks)}</div>'
    elif resolved_layout == "hero_top":
        if aside_html.strip():
            body_sections.append(f'<div class="slot-hero">{aside_html}</div>')
        if main_html.strip():
            body_sections.append(f'<div class="slot-col">{main_html}</div>')
    elif resolved_layout == "activity_grid":
        if main_html.strip():
            body_sections.append(f'<div class="slot-col">{main_html}</div>')
        if aside_html.strip():
            body_sections.append(f'<div class="slot-hero">{aside_html}</div>')
    else:
        if aside_html.strip():
            body_sections.append(f'<div class="slot-col">{aside_html}</div>')
        if main_html.strip():
            body_sections.append(f'<div class="slot-col">{main_html}</div>')

    if footer_blocks:
        footer_cls = "slot-col slot-full" if resolved_layout == "split_2col" else "slot-col"
        body_sections.append(f'<div class="{footer_cls}">{_join(footer_blocks)}</div>')

    if tpl == "back_cover" or migrated.page_type == PageType.BACK_COVER:
        body_sections.append(
            '<div style="margin-top:auto;display:flex;justify-content:flex-end">'
            '<div style="border:1px solid #94A3B8;border-radius:6px;padding:3mm 6mm;text-align:center;font-family:Courier New,monospace;font-size:9pt;color:#475569">'
            'ISBN / BARCODE<br/>||||||||||||||||||||</div></div>'
        )

    meta = migrated.metadata or {}
    style_overrides: List[str] = []
    if meta.get("font_size_override_pt") is not None:
        style_overrides.append(f"--body-pt:{float(meta['font_size_override_pt'])}pt")
    if meta.get("section_gap_override_mm") is not None:
        style_overrides.append(f"--sec-gap:{float(meta['section_gap_override_mm'])}mm")
    if meta.get("line_height_override") is not None:
        style_overrides.append(f"--line-h:{float(meta['line_height_override'])}")
    if meta.get("body_justify"):
        style_overrides.append(f"--body-justify:{_esc(meta['body_justify'])}")
    style_attr = f' style="{"; ".join(style_overrides)}"' if style_overrides else ""

    is_story = tpl == "story" or migrated.page_type == PageType.STORY
    prev_page = next((p for p in all_pages if p.page_number == migrated.page_number - 1), None)
    cur_story_key = (getattr(migrated, "story_id", None) or (migrated.chapter or "")).strip().lower()
    prev_story_key = (getattr(prev_page, "story_id", None) or (prev_page.chapter or "")).strip().lower() if prev_page else ""
    same_story_as_prev = bool(
        cur_story_key
        and prev_story_key == cur_story_key
        and cur_story_key not in ("", "cover", "front matter", "back cover", "lesson")
    )
    is_continuation = is_story and (bool((migrated.metadata or {}).get("split_from")) or same_story_as_prev)
    is_toc_cls = " is-toc" if (tpl == "toc" or migrated.page_type == PageType.TABLE_OF_CONTENTS) else ""
    is_bc_cls = " is-back-cover" if (tpl == "back_cover" or migrated.page_type == PageType.BACK_COVER) else ""
    extra_cls = (" is-story" if is_story else "") + (" is-continuation" if is_continuation else "") + is_toc_cls + is_bc_cls

    kit_seed = f"{book.book_id or ''}:{book.config.title or ''}".encode("utf-8")
    card_kit_id = sum(kit_seed) % 4
    layout_cls = f"layout-{resolved_layout.replace('_', '-')}"
    custom_html_raw = str((page.content_data or {}).get("custom_html") or "").strip()
    if is_story and not custom_html_raw:
        convo_turns = _extract_conversation_turns(page, migrated)
        if convo_turns:
            convo_colors = [primary, secondary, "#2563EB", "#E11D48", "#7C3AED", "#0D9488"]
            convo_html_items = []
            for idx_c, turn in enumerate(convo_turns):
                sp = _esc(turn.get("speaker") or f"Speaker {idx_c + 1}")
                ln = _esc(turn.get("line") or "")
                em = turn.get("emoji") or "💬"
                clr = convo_colors[idx_c % len(convo_colors)]
                side_border = f"border-right-color:{clr};" if idx_c % 2 == 1 else f"border-left-color:{clr};"
                convo_html_items.append(
                    f'<div class="convo-card" style="{side_border}">'
                    f'<div class="convo-avatar">{em}</div>'
                    f'<div class="convo-body">'
                    f'<div class="convo-speaker" style="color:{clr};">{sp}</div>'
                    f'<div class="convo-line">&ldquo;{ln}&rdquo;</div>'
                    f'</div></div>'
                )
            emoji_px = max(22, int(getattr(book.config, "emoji_size", 26) or 26))
            is_math_story = any(k in subj_low for k in ("math", "abacus", "arith", "number", "geom", "algebra"))
            math_story_visual = (
                build_math_story_visual_html(convo_turns, primary=primary, secondary=secondary)
                if is_math_story else ""
            )
            convo_cls = "convo-list convo-compact" if (math_story_visual or len(convo_turns) >= 5) else "convo-list"
            convo_block_html = _replace_emojis_with_fluent_3d(
                f'<div class="{convo_cls}">{"".join(convo_html_items)}</div>',
                emoji_size_px=emoji_px,
            )
            layout_cls = "layout-text-focus"
            hero_h = "52mm" if math_story_visual else "74mm"
            hero_cls = "slot-hero math-story-hero" if math_story_visual else "slot-hero"
            _aside_is_fallback_svg = "How You Will Learn" in aside_html
            if aside_html.strip() and not _aside_is_fallback_svg:
                story_img_html = f'<div class="{hero_cls}" style="max-height:{hero_h};overflow:hidden;display:flex;justify-content:center;align-items:center;">{aside_html}</div>'
            else:
                story_txt_blob = " ".join(
                    [str(page.title or ""), str(page.chapter or "")]
                    + [f"{t.get('speaker', '')} {t.get('line', '')}" for t in convo_turns]
                )
                story_chars = detect_characters_in_text(story_txt_blob, max_count=2)
                story_img_html = (
                    build_character_strip_html(story_chars, height_mm=34.0 if math_story_visual else 44.0, uid_prefix=f"st{page.page_number}")
                    if story_chars else (f'<div class="{hero_cls}" style="max-height:{hero_h};overflow:hidden;display:flex;justify-content:center;align-items:center;">{aside_html}</div>' if aside_html.strip() else "")
                )
            body_html_content = f"{story_img_html}{convo_block_html}{math_story_visual}"
        else:
            body_html_content = "".join(body_sections)
    elif custom_html_raw and tpl not in ("cover", "toc", "back_cover"):
        is_math_page = any(k in subj_low for k in ("math", "abacus", "arith", "number", "geom", "algebra"))
        safe_custom_html = _upgrade_activity_html(
            custom_html_raw,
            primary=primary,
            secondary=secondary,
            is_math=is_math_page,
            page_title=str(page.title or migrated.title or ""),
        )
        # Allow the AI to place a relevant diagram or scene visual right inside a card with [[image]]
        _inline_img_html = ""
        if aside_blocks and ("[[image]]" in safe_custom_html or _page_has_diagram or (_page_visual_type == "scene_illustration" and _page_ill_place == "top")):
            _compact_media = "".join(
                _render_image_block(b, project_dir, base_px=210, primary=primary, secondary=secondary)
                for b in aside_blocks
                if b.block_type == BlockType.IMAGE_SLOT
            )
            if _compact_media:
                _inline_img_html = (
                    f'<div style="display:flex;justify-content:center;align-items:center;max-height:60mm;overflow:hidden;margin:1mm auto 2mm;">'
                    f'{_compact_media}</div>'
                )
        if "[[image]]" in safe_custom_html:
            safe_custom_html = safe_custom_html.replace("[[image]]", _inline_img_html)
            _top_visual_html = ""
        elif _inline_img_html and (_page_has_diagram or (_page_visual_type == "scene_illustration" and _page_ill_place == "top")):
            _top_visual_html = _inline_img_html
        else:
            _top_visual_html = ""
        if not _inline_img_html and not _top_visual_html:
            safe_custom_html = inject_character_svgs_html(safe_custom_html)
        safe_custom_html = enrich_picture_emojis_html(safe_custom_html, is_math=is_math_page)
        emoji_px = max(30, int(getattr(book.config, "emoji_size", 32) or 32))
        safe_custom_html = _replace_emojis_with_fluent_3d(safe_custom_html, emoji_size_px=emoji_px)
        # Always give AI-designed custom_html the full 100% page width, with direct card children for flex gap
        layout_cls = "layout-text-focus"
        _card_cnt = len(re.findall(r'border-left\s*:\s*5(?:\.5)?px|class="ai-card"', safe_custom_html, flags=re.IGNORECASE))
        _draw_cnt = safe_custom_html.lower().count("wb-draw-box")
        _wl_cnt = safe_custom_html.lower().count("write-lines")
        _has_tbl = "<table" in safe_custom_html.lower()
        _has_chart = "grid-template-columns:repeat(10,1fr)" in safe_custom_html.lower()
        _abacus_cnt = safe_custom_html.lower().count('viewbox="0 0 100 98"')
        _has_awning = "height:4.2mm;border-bottom" in safe_custom_html.lower()
        _is_compact = (
            _card_cnt >= 4
            or (
                _card_cnt >= 3
                and (
                    _draw_cnt >= 2
                    or _wl_cnt >= 3
                    or _abacus_cnt >= 2
                    or _has_awning
                    or (_has_tbl and (_has_chart or _draw_cnt >= 1 or _wl_cnt >= 1 or _abacus_cnt >= 1))
                )
            )
            or (_has_chart and _card_cnt >= 3)
        )
        _plain_word_cnt = len(re.sub(r"<[^>]+>", " ", safe_custom_html).split())
        _li_cnt = safe_custom_html.lower().count("<li")
        _is_spacious = (
            not _is_compact
            and _card_cnt in (1, 2)
            and not _has_chart
            and not _has_tbl
            and _plain_word_cnt < 150
            and _wl_cnt <= 2
            and _li_cnt <= 6
            and not _top_visual_html
        )
        _compact_cls = " is-compact-fit" if _is_compact else (" is-spacious-page" if _is_spacious else "")
        body_html_content = f'<div class="ai-custom-page{_compact_cls}">{_top_visual_html}{safe_custom_html}</div>'
    else:
        body_html_content = "".join(body_sections)

    return f"""
    <section class="book-page card-kit-{card_kit_id}{extra_cls}" data-layout="{_esc(resolved_layout)}"{style_attr}>
      <div class="crop-marks">
        <span class="cm cm-tl"></span><span class="cm cm-tr"></span>
        <span class="cm cm-bl"></span><span class="cm cm-br"></span>
      </div>
      {border_html}
      {interior_logo_html}
      <div class="book-page-inner">
        {header_html}
        <main class="page-body {layout_cls}">
          {body_html_content}
        </main>
        {footer_html}
      </div>
    </section>
    """


def _build_google_fonts_links(book: BookProject) -> str:
    from urllib.parse import quote_plus

    system_fonts = {"comic sans ms", "trebuchet ms", "georgia", "arial", "times new roman", "segoe ui", "nirmala ui"}
    weight_map = {
        "andika": "400;700",
        "fredoka": "400;500;600;700",
        "merriweather": "400;700",
    }
    fams: List[str] = []
    def _add(fam: Any) -> None:
        if fam and str(fam).strip():
            s = str(fam).strip()
            if s.lower() not in system_fonts and s not in fams:
                fams.append(s)
    _add(getattr(book.config, "heading_font", None))
    _add(getattr(book.config, "body_font", None))
    ut = getattr(book.config, "typography", None)
    if ut is not None:
        ut_dict = ut.model_dump(exclude_none=True) if hasattr(ut, "model_dump") else (ut if isinstance(ut, dict) else {})
        for grp in ut_dict.values():
            if isinstance(grp, dict):
                _add(grp.get("font_family"))
    if not fams:
        return ""
    return "\n  ".join(
        f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family={quote_plus(f)}:wght@{weight_map.get(f.lower(), "400;500;600;700;800")}&display=swap" />'
        for f in fams
    )


_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\u2600-\u27BF"
    "]+",
)


def _get_cached_emoji_src(hex_cp: str) -> str:
    """Return a local data:image/svg+xml URI for the emoji from the bundled Twemoji library (or cache from CDN)."""
    backend_root = Path(__file__).resolve().parents[3]
    cache_dir = backend_root / "storage" / "assets" / "emojis"
    fallback_dirs = [
        cache_dir / f"{hex_cp}.svg",
        backend_root / "assets" / "emoji" / f"emoji_u{hex_cp}.svg",
        Path("storage/assets/emojis") / f"{hex_cp}.svg",
    ]
    for cand in fallback_dirs:
        if cand.exists():
            b64 = base64.b64encode(cand.read_bytes()).decode("ascii")
            return f"data:image/svg+xml;base64,{b64}"
    svg_path = cache_dir / f"{hex_cp}.svg"
    url = f"https://cdn.jsdelivr.net/gh/jdecked/twemoji@latest/assets/svg/{hex_cp}.svg"
    try:
        import urllib.request
        with urllib.request.urlopen(url, timeout=3) as resp:
            data = resp.read()
        if data and b"<svg" in data:
            cache_dir.mkdir(parents=True, exist_ok=True)
            svg_path.write_bytes(data)
            b64 = base64.b64encode(data).decode("ascii")
            return f"data:image/svg+xml;base64,{b64}"
    except Exception:
        pass
    return url


def _replace_emojis_with_fluent_3d(html: str, emoji_size_px: int = 24) -> str:
    """Replace Unicode emojis in HTML with cached local Twemoji SVGs (with safe text fallback)."""
    sz = max(12, min(48, int(emoji_size_px or 24)))
    def _sub(match: re.Match) -> str:
        seq = match.group(0)
        out = []
        for ch in seq:
            cp = ord(ch)
            # Skip variation selectors, ZWJ joiners, skin-tone & hair-component modifiers as standalone blobs
            if cp in (0xFE0F, 0xFE0E, 0x200D) or (0x1F3FB <= cp <= 0x1F3FF) or (0x1F9B0 <= cp <= 0x1F9B3):
                continue
            hex_cp = f"{cp:x}"
            src = _get_cached_emoji_src(hex_cp)
            out.append(
                f'<img class="fluent-emoji" src="{src}" alt="{ch}" '
                f'onerror="this.replaceWith(document.createTextNode(this.alt))" />'
            )
            # Avoid rendering duplicate second faces inside a single ZWJ sequence (e.g. 👨‍👩‍👧)
            if "\u200d" in seq:
                break
        return "".join(out)

    return _EMOJI_RE.sub(_sub, html)


_FRIENDLY_AVATAR_RANGES = (
    (0x1F600, 0x1F64F),  # Emoticons / faces
    (0x1F466, 0x1F478),  # People (boy, girl, man, woman, etc.)
    (0x1F9D1, 0x1F9DD),  # Inclusive people / kids
    (0x1F400, 0x1F43F),  # Animals
    (0x1F980, 0x1F9AE),  # More animals
    (0x1F910, 0x1F92F),  # Expressive faces
)
_FALLBACK_SPEAKER_AVATARS = ("👧", "👦", "🧒", "👩", "👨", "🙂")


def _safe_avatar_emoji(raw_emoji: str, speaker: str, speaker_map: Dict[str, str]) -> str:
    """Keeps one consistent friendly face/person/animal emoji per speaker, replacing random symbols (1234, +, 🎉)."""
    key = (speaker or "speaker").strip().lower()
    if key in speaker_map:
        return speaker_map[key]
    em = (raw_emoji or "").strip()
    if em:
        cp = ord(em[0])
        if any(lo <= cp <= hi for lo, hi in _FRIENDLY_AVATAR_RANGES):
            speaker_map[key] = em
            return em
    speaker_map[key] = _FALLBACK_SPEAKER_AVATARS[len(speaker_map) % len(_FALLBACK_SPEAKER_AVATARS)]
    return speaker_map[key]


def _extract_conversation_turns(page: PageData, migrated: PageData) -> List[Dict[str, str]]:
    """Returns character conversation turns (speaker + spoken line + emoji) for story pages, avoiding paragraph walls."""
    cd = getattr(page, "content_data", None) or {}
    speaker_map: Dict[str, str] = {}
    raw_dialogue = cd.get("dialogue")
    if isinstance(raw_dialogue, list) and raw_dialogue:
        out: List[Dict[str, str]] = []
        for idx, d in enumerate(raw_dialogue, start=1):
            if isinstance(d, dict) and str(d.get("line", "")).strip():
                sp = str(d.get("speaker") or f"Speaker {idx}").strip()
                out.append({
                    "speaker": sp,
                    "line": str(d.get("line")).strip().strip('"\u201c\u201d'),
                    "emoji": _safe_avatar_emoji(str(d.get("emoji") or ""), sp, speaker_map),
                })
        if out:
            return out

    # Fallback for existing story pages that store text in paragraphs/blocks:
    # extract spoken lines ("...") and label each turn with the nearest character/noun.
    raw_text = ""
    for b in migrated.blocks:
        if b.block_type == BlockType.PARAGRAPH and (b.text or "").strip():
            raw_text += ("\n\n" + b.text.strip())
    if not raw_text.strip() and isinstance(cd.get("paragraphs"), list):
        raw_text = "\n\n".join(str(p) for p in cd["paragraphs"] if str(p).strip())
    if not raw_text.strip():
        return []

    char_emoji_map = {
        "rabbit": "🐰",
        "goat": "🐐",
        "elephant": "🐘",
        "boy": "👦",
        "girl": "👧",
        "chandru": "👦",
        "janu": "👧",
        "teacher": "🧑‍🏫",
        "friend": "🙂",
        "amma": "👩",
        "mother": "👩",
        "father": "👨",
    }
    turns: List[Dict[str, str]] = []
    for para in [p.strip() for p in raw_text.split("\n\n") if p.strip()]:
        quotes = re.findall(r'["\u201c]([^"\u201d]+)["\u201d]', para)
        if quotes:
            # Guess speaker from mentioned character name in the same paragraph
            p_low = para.lower()
            speaker = "Speaker"
            emoji = "💬"
            for word, em in char_emoji_map.items():
                if word in p_low:
                    speaker = word.title()
                    emoji = em
                    break
            # If the paragraph says `I said, "..."`, attribute to Boy/Narrator
            if re.search(r'\bI\s+(?:said|asked|replied|shouted)\b', para):
                speaker = "Me"
                emoji = "👦"
            for q in quotes:
                clean_q = q.strip()
                if clean_q:
                    turns.append({"speaker": speaker, "line": clean_q, "emoji": emoji})
        else:
            turns.append({"speaker": f"Line {len(turns) + 1}", "line": para, "emoji": "💬"})
    return turns


from app.services.assets.character_svgs import (
    build_character_strip_html,
    detect_characters_in_text,
)
from app.services.assets.emoji_enricher import enrich_picture_emojis_html
from app.services.rendering.workbook_components import (
    build_math_story_visual_html,
    enrich_math_cards_html,
    expand_workbook_shortcodes,
    inject_character_svgs_html,
    render_habit_pencil_strip_svg,
    sanitize_student_cards_html,
)


def _upgrade_activity_html(
    raw_html: str,
    primary: str = "#1B7F5C",
    secondary: str = "#F59E0B",
    is_math: bool = False,
    page_title: str = "",
) -> str:
    """Sanitizes LLM-generated worksheet HTML and upgrades rough form tags into crisp print-ready workbook widgets."""
    out = re.sub(r"<script\b[^>]*>.*?</script>", "", raw_html, flags=re.IGNORECASE | re.DOTALL)
    out = expand_workbook_shortcodes(out, primary=primary, secondary=secondary)
    # Only strip inline font-family so book typography wins while preserving intentional label/quote sizes
    out = re.sub(r"\bfont-family\s*:[^;\"']+;?", "", out, flags=re.IGNORECASE)
    out = re.sub(r"comic sans ms", "Nunito", out, flags=re.IGNORECASE)

    # 1. Replace <textarea>...</textarea> with print-ready 4-line red/blue ruled handwriting bands
    ruled_lines_html = (
        '<div class="write-lines"><span></span><span></span></div>'
        '<div class="write-lines"><span></span><span></span></div>'
    )
    out = re.sub(r"<textarea\b[^>]*>.*?</textarea>", ruled_lines_html, out, flags=re.IGNORECASE | re.DOTALL)

    # 2. Deduplicate double-printed radio labels like: <input type="radio" ...> a <label ...>a</label>
    def _dedup_radio(m: re.Match) -> str:
        plain_txt = (m.group(1) or "").strip()
        lbl_txt = (m.group(2) or "").strip()
        chosen = lbl_txt or plain_txt
        return f'<span class="wb-choice"><span class="wb-radio"></span>{chosen}</span>'

    out = re.sub(
        r'<input\b[^>]*type=["\']radio["\'][^>]*\/?>\s*([^<]{1,24}?)\s*<label\b[^>]*>\s*([^<]{1,24}?)\s*</label>',
        _dedup_radio,
        out,
        flags=re.IGNORECASE,
    )
    # Replace remaining standalone <input type="radio">, <input type="checkbox">, and <input type="text"> with printable hollow shapes / blanks
    out = re.sub(r'<input\b[^>]*type=["\']radio["\'][^>]*\/?>', '<span class="wb-radio"></span>', out, flags=re.IGNORECASE)
    out = re.sub(r'<input\b[^>]*type=["\']checkbox["\'][^>]*\/?>', '<span class="wb-chk"></span>', out, flags=re.IGNORECASE)
    out = re.sub(r'<input\b[^>]*type=["\']text["\'][^>]*\/?>', '<span class="wb-blank"></span>', out, flags=re.IGNORECASE)

    # 3. Fix double bullets like "• • " or "<li>• "
    out = re.sub(r"•\s*•\s*", "• ", out)
    out = re.sub(r"(<li\b[^>]*>)\s*•\s*", r"\1", out, flags=re.IGNORECASE)

    # 4. Upgrade plain numbered card headings (e.g. <h3>1. Dictation Words</h3> or <h3>1 Read & Explore</h3>)
    #    into crisp colored rounded-square badge headers matching the card accent sequence
    badge_palette = [secondary, primary, "#2563EB", "#E11D48", "#7C3AED", "#0D9488"]
    card_idx = [0]

    def _badge_h3(m: re.Match) -> str:
        attrs = m.group(1) or ""
        num = m.group(2)
        rest = m.group(3)
        if 'act-num' in rest or 'card-num' in rest:
            return m.group(0)
        color = badge_palette[card_idx[0] % len(badge_palette)]
        card_idx[0] += 1
        return (
            f'<h3{attrs}><span class="act-num" style="--badge-clr:{color};">{num}</span>'
            f'{rest}</h3>'
        )

    out = re.sub(
        r"<h3([^>]*)>\s*(\d{1,2})(?:\uFE0F?\u20E3|[.)]+)?\s+(.+?)</h3>",
        _badge_h3,
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # 5. Replace 3+ consecutive underscores with crisp solid bottom-border blanks
    out = re.sub(r"_{3,}", '<span class="wb-blank"></span>', out)

    # 6. Soften excess inline bottom margins on cards so flex gap owns spacing uniformly
    out = re.sub(r"margin-bottom\s*:\s*14px\s*;?", "margin-bottom:0;", out, flags=re.IGNORECASE)

    # 7. Convert empty cells in "I Can..." self-check tables (Yes ○ | No ○) into printable hollow circles
    def _fill_empty_td(m: re.Match) -> str:
        attrs = m.group(1) or ""
        if "style=" in attrs.lower():
            attrs = re.sub(r'style=(["\'])(.*?)\1', r'style=\1\2;text-align:center;\1', attrs, count=1, flags=re.IGNORECASE)
        else:
            attrs = f'{attrs} style="text-align:center;"'
        return f'<td{attrs}><span class="wb-radio"></span></td>'

    out = re.sub(r"<td\b([^>]*)>\s*</td>", _fill_empty_td, out, flags=re.IGNORECASE)

    # 8. Label bare paired checkboxes inside "True or False" cards so choices are never unlabeled (☐ ☐ -> ☐ True  ☐ False)
    def _label_true_false_card(m: re.Match) -> str:
        block = m.group(0)
        if re.search(r"true\s+or\s+false", block, flags=re.IGNORECASE) and not re.search(
            r'wb-chk"[^>]*>\s*</span>\s*true\b', block, flags=re.IGNORECASE
        ):
            block = re.sub(
                r'<span\s+class="wb-chk">\s*</span>\s*<span\s+class="wb-chk">\s*</span>',
                '<span class="wb-choice" style="margin-left:8px;"><span class="wb-chk"></span> True</span>'
                '<span class="wb-choice" style="margin-left:6px;"><span class="wb-chk"></span> False</span>',
                block,
                flags=re.IGNORECASE,
            )
        return block

    out = re.sub(
        r"<div\b[^>]*border-left[^>]*>.*?</div>",
        _label_true_false_card,
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # 9. Keep raw mixed text/emoji inside .wb-odd-strip (e.g. "2 🐸 4 🐸 6 🐸 8 🐸 10") on one balanced horizontal row
    def _fix_inline_odd_strip(m: re.Match) -> str:
        cls_attr = m.group(1)
        inner = m.group(2).strip()
        if "<div" in inner.lower() or "<span" in inner.lower() or "<label" in inner.lower():
            return m.group(0)
        tokens = [t for t in inner.split() if t]
        if len(tokens) < 2:
            return m.group(0)
        wrapped = "".join(f'<span class="wb-odd-token">{t}</span>' for t in tokens)
        return f'<div class="{cls_attr} wb-odd-inline">{wrapped}</div>'

    out = re.sub(
        r'<div\s+class="([^"]*\bwb-odd-strip\b[^"]*)"\s*>(.*?)</div>',
        _fix_inline_odd_strip,
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # 10. Fix .wb-story-box flex-stretching: wrap text+blanks in .wb-story-text and anchor trailing emoji right
    def _fix_story_box(m: re.Match) -> str:
        inner = m.group(1).strip()
        if "wb-story-text" in inner:
            return m.group(0)
        em_tail = re.search(r"([\U0001F300-\U0001FAFF\u2600-\u27BF]+)\s*$", inner)
        if em_tail:
            txt = inner[: em_tail.start()].strip()
            ico = em_tail.group(1)
            return f'<div class="wb-story-box"><span class="wb-story-text">{txt}</span><span class="wb-story-icon">{ico}</span></div>'
        return f'<div class="wb-story-box"><span class="wb-story-text">{inner}</span></div>'

    out = re.sub(
        r'<div\s+class="wb-story-box"\s*>(.*?)</div>',
        _fix_story_box,
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # 11. Upgrade inline picture-order rows: <p><span class="wb-num-box"></span> 🐇 <span class="wb-num-box"></span> 🐐</p>
    def _fix_order_row(m: re.Match) -> str:
        inner = m.group(1).strip()
        if inner.count("wb-num-box") < 2:
            return m.group(0)
        pieces = re.split(r'(<span\s+class="wb-num-box">\s*</span>)', inner, flags=re.IGNORECASE)
        tiles: List[str] = []
        i = 0
        while i < len(pieces):
            if re.fullmatch(r'<span\s+class="wb-num-box">\s*</span>', pieces[i], flags=re.IGNORECASE):
                label = pieces[i + 1].strip() if i + 1 < len(pieces) else ""
                if label:
                    tiles.append(f'<div class="wb-order-tile"><div>{label}</div><span class="wb-num-box"></span></div>')
                i += 2
            else:
                i += 1
        if len(tiles) >= 2:
            return f'<div class="wb-order-row">{"".join(tiles)}</div>'
        return m.group(0)

    out = re.sub(r"<p\b[^>]*>((?:(?!<p\b).)*wb-num-box.*)</p>", _fix_order_row, out, flags=re.IGNORECASE | re.DOTALL)

    # 12. Auto-number bare repeated <p> fill-blank rows (___ word) into a crisp 2-column numbered tile grid,
    #     and auto-number bare repeated <p>👂 ...</p> rows into 1, 2, 3 numbered listen-and-tick lines.
    def _number_blank_run(m: re.Match) -> str:
        paras = re.findall(r"<p\b[^>]*>(.*?)</p>", m.group(0), flags=re.IGNORECASE | re.DOTALL)
        if len(paras) < 2:
            return m.group(0)
        items_html = []
        for idx_p, p_inner in enumerate(paras, start=1):
            p_clean = p_inner.strip()
            items_html.append(
                f'<div class="wb-blank-item"><span class="wb-item-num">{idx_p}</span><span>{p_clean}</span></div>'
            )
        return f'<div class="wb-blank-grid">{"".join(items_html)}</div>'

    out = re.sub(
        r'(?:<p\b[^>]*>\s*<span\s+class="wb-blank">\s*</span>[^<]{1,45}</p>\s*){2,}',
        _number_blank_run,
        out,
        flags=re.IGNORECASE,
    )

    def _number_listen_run(m: re.Match) -> str:
        paras = re.findall(r"<p\b[^>]*>(.*?)</p>", m.group(0), flags=re.IGNORECASE | re.DOTALL)
        if len(paras) < 2:
            return m.group(0)
        rows = []
        for idx_p, p_inner in enumerate(paras, start=1):
            rows.append(f'<div class="wb-listen-row"><span class="wb-item-num">{idx_p}</span><span>{p_inner.strip()}</span></div>')
        return "".join(rows)

    out = re.sub(
        r'(?:<p\b[^>]*>\s*👂.*?</p>\s*){2,}',
        _number_listen_run,
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # 13. Auto-reflow long vertical lists of short words (e.g. 10 dictation words / 18 phonic drill words)
    #     into crisp 2- or 3-column grids so pages NEVER shrink down to tiny unreadable font sizes!
    def _multicol_short_list(m: re.Match) -> str:
        tag = m.group(1).lower()
        attrs = m.group(2) or ""
        inner = m.group(3)
        if "wb-word-cols-" in attrs:
            return m.group(0)
        items = re.findall(r"<li\b[^>]*>(.*?)</li>", inner, flags=re.IGNORECASE | re.DOTALL)
        if len(items) < 6:
            return m.group(0)
        plain_lens = [len(re.sub(r"<[^>]+>", "", it).strip()) for it in items]
        if max(plain_lens, default=99) > 22:
            return m.group(0)
        cols_cls = "wb-word-cols-3" if len(items) >= 12 else "wb-word-cols-2"
        if "class=" in attrs.lower():
            attrs = re.sub(r'class=(["\'])(.*?)\1', rf'class=\1\2 {cols_cls}\1', attrs, count=1, flags=re.IGNORECASE)
        else:
            attrs = f'{attrs} class="{cols_cls}"'
        return f"<{tag}{attrs}>{inner}</{tag}>"

    out = re.sub(
        r"<(ol|ul)\b([^>]*)>(.*?)</\1>",
        _multicol_short_list,
        out,
        flags=re.IGNORECASE | re.DOTALL,
    )

    # 14. Universal student-page guard: drop Teacher's Notes cards, cap emoji stacks, densify 6+ tile grids (ALL subjects!)
    out = sanitize_student_cards_html(out, is_math=is_math)

    # 15. Deterministically inject crisp Maths/Abacus SVGs (never leaks answers, safe on task/reflection cards)
    if is_math:
        out = enrich_math_cards_html(out, primary=primary, secondary=secondary, page_title=page_title)

    # 16. Compact padding on cards holding 6+ .wb-story-box rows so text stays full readable size instead of zooming down
    if out.count('class="wb-story-box"') >= 6:
        out = f'<div class="wb-story-compact" style="display:flex;flex-direction:column;gap:3.2mm;width:100%;">{out}</div>'

    return out


_AUTO_FIT_SCRIPT = """<script>
window.addEventListener("load", function () {
  document.querySelectorAll(".book-page").forEach(function (page) {
    var body = page.querySelector(".page-body");
    if (!body) return;
    var target = page.querySelector(".ai-custom-page") || body;
    var z = 1.0;
    // Keep airy card gaps, line-height, and writing space intact; scale proportionally only if needed
    while (body.scrollHeight > body.clientHeight + 2 && z > 0.74) {
      z = Math.round((z - 0.02) * 100) / 100;
      target.style.zoom = String(z);
    }
  });
});
</script>"""


def render_page_html(
    book: BookProject,
    page: PageData,
    all_pages: Optional[List[PageData]] = None,
    project_dir: Optional[Path] = None,
    bleed_mm: float = 0.0,
    crop_marks: bool = False,
    for_web_preview: bool = False,
) -> str:
    css = _base_css(book, bleed_mm=bleed_mm, crop_marks=crop_marks, for_web_preview=for_web_preview)
    inner = _render_single_page_inner(book, page, all_pages or [page], project_dir)
    lang_code = _html_lang_code(book.config.language)
    gf_links = _build_google_fonts_links(book)
    return f"""<!DOCTYPE html>
<html lang="{lang_code}">
<head>
  <meta charset="utf-8" />
  <title>{_esc(page.title)}</title>
  {gf_links}
  <style>{css}</style>
</head>
<body>
  {inner}
  {_AUTO_FIT_SCRIPT}
</body>
</html>"""


def render_full_book_html(
    book: BookProject,
    pages: List[PageData],
    project_dir: Optional[Path] = None,
    bleed_mm: float = 0.0,
    crop_marks: bool = False,
) -> str:
    css = _base_css(book, bleed_mm=bleed_mm, crop_marks=crop_marks)
    sections = "\n".join(
        _render_single_page_inner(book, p, pages, project_dir)
        for p in pages
        if p.page_type != PageType.ANSWER_KEY
        and "answer key" not in (p.title or "").lower()
        and "answer key" not in (p.chapter or "").lower()
    )
    lang_code = _html_lang_code(book.config.language)
    gf_links = _build_google_fonts_links(book)
    return f"""<!DOCTYPE html>
<html lang="{lang_code}">
<head>
  <meta charset="utf-8" />
  <title>{_esc(book.config.title)}</title>
  {gf_links}
  <style>{css}</style>
</head>
<body>
  {sections}
  {_AUTO_FIT_SCRIPT}
</body>
</html>"""
