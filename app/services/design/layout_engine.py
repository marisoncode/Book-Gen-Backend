from __future__ import annotations

from typing import Any, Dict, List, Optional
import textwrap
from app.schemas.book import (
    AssetMetadata,
    BookProject,
    ElementStyle,
    ElementType,
    OutlinePageSpec,
    PageData,
    PageElement,
    PageType,
)
from app.services.design.border_generator import generate_unique_book_border_svg
from app.services.design.themes import get_theme


def _contrast_text_color(bg_hex: str) -> str:
    """Returns dark slate on light/bright backgrounds (e.g. yellow/amber) and white on dark backgrounds."""
    clean = (bg_hex or "#1B7F5C").strip().lstrip("#")
    if len(clean) != 6:
        return "#FFFFFF"
    try:
        r = int(clean[0:2], 16) / 255.0
        g = int(clean[2:4], 16) / 255.0
        b = int(clean[4:6], 16) / 255.0
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        return "#0F172A" if lum > 0.52 else "#FFFFFF"
    except ValueError:
        return "#FFFFFF"


def _measure_text_height_mm(
    text: str,
    width_mm: float,
    font_size_pt: float,
    line_height: float = 1.45,
) -> float:
    if not text.strip():
        return 8.0
    char_w_mm = max(1.2, font_size_pt * 0.48 * 0.3527)
    max_chars = max(10, int(width_mm / char_w_mm))
    total_lines = 0
    for raw_line in text.split("\n"):
        if not raw_line.strip():
            total_lines += 1
        else:
            total_lines += max(1, len(textwrap.wrap(raw_line, width=max_chars, break_long_words=False)))
    line_mm = font_size_pt * 0.3527 * line_height
    return round(total_lines * line_mm + 2.0, 1)


def compose_page_layout(
    book: BookProject,
    spec: OutlinePageSpec,
    content_data: Dict[str, Any],
    asset: Optional[AssetMetadata] = None,
    svg_markup: Optional[str] = None,
) -> PageData:
    """
    Composes a balanced, tightly aligned PageData with consistent card padding,
    styled page-number badges, and zero wasted whitespace inside A4 margins.
    """
    dims = book.config.dimensions
    theme = get_theme(
        book.config.theme_id,
        primary_override=book.config.primary_color,
        secondary_override=book.config.secondary_color,
    )
    h_font = book.config.heading_font or theme["heading_font"]
    h_size = book.config.heading_font_size or 14.0
    h_weight = book.config.heading_font_weight or "bold"
    b_font = book.config.body_font or theme["body_font"]
    b_size = book.config.body_font_size or 11.0
    b_weight = book.config.body_font_weight or "normal"
    primary = theme["primary_color"]
    secondary = theme["secondary_color"]
    accent = theme["accent_color"]

    page_id = f"page_{spec.page_number:03d}"
    elements: List[PageElement] = []
    z = 1

    def add_el(
        eid: str,
        etype: ElementType,
        layer: str,
        x: float,
        y: float,
        w: float,
        h: float,
        style: ElementStyle,
        content: Optional[str] = None,
        asset_id: Optional[str] = None,
        asset_path: Optional[str] = None,
        el_svg: Optional[str] = None,
        structured_data: Optional[Dict[str, Any]] = None,
    ) -> None:
        nonlocal z
        elements.append(
            PageElement(
                element_id=f"{page_id}_{eid}",
                element_type=etype,
                layer_name=layer,
                x_mm=round(x, 2),
                y_mm=round(y, 2),
                width_mm=round(w, 2),
                height_mm=round(h, 2),
                z_index=z,
                style=style,
                content=content,
                asset_id=asset_id,
                asset_path=asset_path,
                svg_markup=el_svg,
                structured_data=structured_data,
            )
        )
        z += 1

    w_mm = dims.width_mm
    h_mm = dims.height_mm
    m_left = dims.margin_inner_mm
    m_right = dims.margin_outer_mm
    content_w = w_mm - m_left - m_right
    pad_x = 5.0
    pad_y = 4.0

    def _add_bottom_filler(y_start: float, title: str, kind: str = "notes") -> None:
        # Intentional whitespace is preferred over artificial filler boxes.
        return
        box_h = min(68.0, rem)
        add_el(
            "filler_bg",
            ElementType.RECTANGLE,
            "Activities",
            m_left,
            y_start,
            content_w,
            box_h,
            ElementStyle(fill="#F8FAFC", stroke="#CBD5E1", stroke_width=0.5, border_radius=3.5),
        )
        add_el(
            "filler_title",
            ElementType.TEXT,
            "Headings",
            m_left + pad_x,
            y_start + 3.0,
            content_w - 2 * pad_x,
            9.0,
            ElementStyle(font_family=h_font, font_size=10.0, font_weight="bold", line_height=1.3, color=primary),
            content=title,
        )
        if kind == "checklist":
            add_el(
                "filler_chk",
                ElementType.TEXT,
                "Activities",
                m_left + pad_x,
                y_start + 13.5,
                content_w - 2 * pad_x,
                9.0,
                ElementStyle(font_family=b_font, font_size=9.5, color="#334155"),
                content="How confident do you feel?    [  ] Need More Practice    [  ] Getting There    [  ] Mastered It!",
            )
            line_y = y_start + 25.0
        elif kind == "score":
            add_el(
                "filler_score",
                ElementType.TEXT,
                "Activities",
                m_left + pad_x,
                y_start + 13.5,
                content_w - 2 * pad_x,
                9.0,
                ElementStyle(font_family=b_font, font_size=9.5, font_weight="bold", color="#334155"),
                content="Total Score:  _____ / _____        Checked By: ____________________        Date: ____/____/______",
            )
            line_y = y_start + 25.0
        else:
            line_y = y_start + 15.0

        line_idx = 0
        while line_y + 4.0 <= y_start + box_h - 3.0 and line_idx < 4:
            add_el(
                f"filler_line_{line_idx}",
                ElementType.LINE,
                "Activities",
                m_left + pad_x,
                line_y,
                content_w - 2 * pad_x,
                0.35,
                ElementStyle(stroke="#CBD5E1", stroke_width=0.45),
            )
            line_y += 9.5
            line_idx += 1

    pt = spec.page_type

    # 1. Background
    bg_color = theme["surface_color"] if pt == PageType.COVER else "#FFFFFF"
    add_el(
        "bg",
        ElementType.RECTANGLE,
        "Background",
        0,
        0,
        w_mm,
        h_mm,
        ElementStyle(fill=bg_color, stroke="none", stroke_width=0),
    )

    if pt == PageType.COVER:
        cover_style = getattr(book.config, "cover_style", "modern_bold") or "modern_bold"
        cover_border_svg = generate_unique_book_border_svg(book, width_mm=w_mm, height_mm=h_mm)
        add_el(
            "cover_border",
            ElementType.BORDER,
            "Page Border",
            0,
            0,
            w_mm,
            h_mm,
            ElementStyle(fill="none", stroke=primary, stroke_width=1.5),
            el_svg=cover_border_svg,
        )

        if cover_style == "minimal_academic":
            add_el(
                "cover_bg_top",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                16,
                16,
                w_mm - 32,
                4,
                ElementStyle(fill=primary, border_radius=2.0),
            )
            add_el(
                "cover_badge",
                ElementType.TEXT,
                "Headings",
                20,
                26,
                w_mm - 40,
                7,
                ElementStyle(font_family=b_font, font_size=10, font_weight="bold", text_align="left", color=secondary),
                content=str(content_data.get("badge", f"{book.config.subject.upper()}  •  AGES {book.config.age_group}")),
            )
            add_el(
                "cover_title",
                ElementType.HEADING,
                "Headings",
                20,
                36,
                w_mm - 40,
                32,
                ElementStyle(font_family=h_font, font_size=26, font_weight="bold", line_height=1.18, text_align="left", color="#0F172A"),
                content=str(content_data.get("title", book.config.title)),
            )
            add_el(
                "cover_divider",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                20,
                72,
                48,
                2.5,
                ElementStyle(fill=primary, border_radius=1.2),
            )
            add_el(
                "cover_subtitle",
                ElementType.TEXT,
                "Headings",
                20,
                79,
                w_mm - 40,
                14,
                ElementStyle(font_family=b_font, font_size=12, line_height=1.35, text_align="left", color="#475569"),
                content=str(content_data.get("subtitle", f"{book.config.grade} Educational Publication")),
            )
            add_el(
                "cover_illustration",
                ElementType.ILLUSTRATION,
                "Illustrations",
                20,
                100,
                w_mm - 40,
                134,
                ElementStyle(border_radius=4.0),
                asset_id=asset.asset_id if asset else None,
                asset_path=asset.relative_path if asset else None,
                el_svg=svg_markup,
            )
        elif cover_style == "playful_storybook":
            add_el(
                "cover_circle_tl",
                ElementType.CIRCLE,
                "Decorative Elements",
                14,
                14,
                22,
                22,
                ElementStyle(fill=secondary, opacity=0.25),
            )
            add_el(
                "cover_circle_tr",
                ElementType.CIRCLE,
                "Decorative Elements",
                w_mm - 36,
                18,
                18,
                18,
                ElementStyle(fill=primary, opacity=0.2),
            )
            add_el(
                "cover_title_card",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                18,
                24,
                w_mm - 36,
                56,
                ElementStyle(fill="#FFFFFF", stroke=secondary, stroke_width=1.2, border_radius=6.0),
            )
            add_el(
                "cover_badge",
                ElementType.TEXT,
                "Headings",
                24,
                29,
                w_mm - 48,
                6,
                ElementStyle(font_family=b_font, font_size=9.5, font_weight="bold", text_align="center", color=secondary),
                content=str(content_data.get("badge", f"Ages {book.config.age_group}  •  {book.config.subject}")),
            )
            add_el(
                "cover_title",
                ElementType.HEADING,
                "Headings",
                24,
                37,
                w_mm - 48,
                28,
                ElementStyle(font_family=h_font, font_size=24, font_weight="bold", line_height=1.18, text_align="center", color=primary),
                content=str(content_data.get("title", book.config.title)),
            )
            add_el(
                "cover_subtitle",
                ElementType.TEXT,
                "Headings",
                26,
                67,
                w_mm - 52,
                10,
                ElementStyle(font_family=b_font, font_size=11.5, text_align="center", color="#475569"),
                content=str(content_data.get("subtitle", f"A Fun {book.config.grade} Workbook")),
            )
            add_el(
                "cover_illustration",
                ElementType.ILLUSTRATION,
                "Illustrations",
                20,
                88,
                w_mm - 40,
                142,
                ElementStyle(border_radius=6.0),
                asset_id=asset.asset_id if asset else None,
                asset_path=asset.relative_path if asset else None,
                el_svg=svg_markup,
            )
        else:
            # modern_bold (default)
            add_el(
                "cover_band",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                16,
                16,
                w_mm - 32,
                13,
                ElementStyle(fill=primary, border_radius=3.5),
            )
            add_el(
                "cover_badge",
                ElementType.TEXT,
                "Headings",
                20,
                19.5,
                w_mm - 40,
                7,
                ElementStyle(
                    font_family=b_font,
                    font_size=10.5,
                    font_weight="bold",
                    text_align="center",
                    color=_contrast_text_color(primary),
                ),
                content=str(content_data.get("badge", f"Ages {book.config.age_group}  •  {book.config.subject}")),
            )
            add_el(
                "cover_title",
                ElementType.HEADING,
                "Headings",
                20,
                38,
                w_mm - 40,
                28,
                ElementStyle(
                    font_family=h_font,
                    font_size=26,
                    font_weight="bold",
                    line_height=1.2,
                    text_align="center",
                    color=primary,
                ),
                content=str(content_data.get("title", book.config.title)),
            )
            add_el(
                "cover_subtitle",
                ElementType.TEXT,
                "Headings",
                24,
                70,
                w_mm - 48,
                14,
                ElementStyle(
                    font_family=b_font,
                    font_size=12.5,
                    line_height=1.35,
                    text_align="center",
                    color="#475569",
                ),
                content=str(content_data.get("subtitle", f"A {book.config.grade} Educational Workbook")),
            )
            add_el(
                "cover_illustration",
                ElementType.ILLUSTRATION,
                "Illustrations",
                20,
                90,
                w_mm - 40,
                136,
                ElementStyle(border_radius=5.0),
                asset_id=asset.asset_id if asset else None,
                asset_path=asset.relative_path if asset else None,
                el_svg=svg_markup,
            )

        pub = (book.config.publisher or "").strip()
        if not pub or pub.lower() == "none":
            pub = (book.config.author or "").strip()
        if not pub or pub.lower() == "none":
            pub = "MI WAY Studio"
        grade_str = (book.config.grade or "Primary").strip()
        lang_str = (book.config.language or "English").strip()

        add_el(
            "cover_footer_bg",
            ElementType.DECORATIVE_SHAPE,
            "Decorative Elements",
            20,
            246,
            w_mm - 40,
            20,
            ElementStyle(fill="#FFFFFF", stroke=secondary, stroke_width=1.0, border_radius=4.0),
        )
        add_el(
            "cover_footer_text",
            ElementType.FOOTER,
            "Body Text",
            26,
            252.5,
            w_mm - 52,
            8,
            ElementStyle(
                font_family=b_font,
                font_size=10.5,
                font_weight="bold",
                line_height=1.35,
                text_align="center",
                color="#1E293B",
            ),
            content=f"{pub}  •  Grade: {grade_str}  •  {lang_str}",
        )
        return PageData(
            page_id=page_id,
            book_id=book.book_id,
            page_number=spec.page_number,
            display_page_number=None if book.config.exclude_cover_numbering else str(spec.page_number),
            page_type=pt,
            title=spec.title,
            chapter=spec.chapter,
            dimensions=dims,
            background={"color": bg_color},
            theme_id=book.config.theme_id,
            elements=elements,
            content_data=content_data,
        )

    # Interior Pages: Designed Ornamental Book Border + Layered Header + Styled Footer & Page Number Pill
    border_svg = generate_unique_book_border_svg(book, width_mm=w_mm, height_mm=h_mm)
    add_el(
        "page_border",
        ElementType.BORDER,
        "Page Border",
        0,
        0,
        w_mm,
        h_mm,
        ElementStyle(fill="none", stroke=primary, stroke_width=0.75),
        el_svg=border_svg,
    )
    # Modern Layered Header: tinted top card + left accent bar + chapter pill + crisp heading
    add_el(
        "header_bg",
        ElementType.DECORATIVE_SHAPE,
        "Decorative Elements",
        m_left,
        14.5,
        content_w,
        15,
        ElementStyle(fill=theme["surface_color"], stroke=primary, stroke_width=0.45, border_radius=3.5),
    )
    add_el(
        "header_accent",
        ElementType.DECORATIVE_SHAPE,
        "Decorative Elements",
        m_left,
        14.5,
        3.8,
        15,
        ElementStyle(fill=primary, border_radius=1.8),
    )
    chapter_label = (spec.chapter or book.config.subject or "LESSON").upper()[:20]
    add_el(
        "header_chapter_pill",
        ElementType.DECORATIVE_SHAPE,
        "Decorative Elements",
        m_left + 7,
        16.2,
        44,
        4.8,
        ElementStyle(fill=secondary, border_radius=2.4),
    )
    add_el(
        "header_chapter_txt",
        ElementType.TEXT,
        "Headings",
        m_left + 7,
        17.1,
        44,
        3.5,
        ElementStyle(
            font_family=b_font,
            font_size=7.5,
            font_weight="bold",
            text_align="center",
            color=_contrast_text_color(secondary),
        ),
        content=chapter_label,
    )
    add_el(
        "page_heading",
        ElementType.HEADING,
        "Headings",
        m_left + 7,
        22.2,
        content_w - 11,
        6.5,
        ElementStyle(
            font_family=h_font,
            font_size=h_size,
            font_weight=h_weight,
            line_height=1.12,
            text_align="left",
            color=primary,
        ),
        content=str(content_data.get("heading", spec.title)),
    )

    # Styled Footer Rule + Book Info + Page Number Pill Badge
    footer_rule_y = h_mm - 21.5
    add_el(
        "footer_rule",
        ElementType.LINE,
        "Decorative Elements",
        m_left,
        footer_rule_y,
        content_w,
        0,
        ElementStyle(stroke="#CBD5E1", stroke_width=0.35),
    )
    footer_text_x = m_left
    if book.config.footer_image_path:
        add_el(
            "footer_logo",
            ElementType.IMAGE,
            "Body Text",
            m_left,
            h_mm - 20.2,
            26,
            7.5,
            ElementStyle(border_radius=1.0),
            asset_path=book.config.footer_image_path,
        )
        footer_text_x = m_left + 29

    add_el(
        "footer_book_title",
        ElementType.FOOTER,
        "Body Text",
        footer_text_x,
        h_mm - 18.8,
        content_w - (footer_text_x - m_left) - 24,
        6,
        ElementStyle(font_family=b_font, font_size=8.5, text_align="left", color="#64748B"),
        content=f"{book.config.title}  •  {spec.chapter or book.config.subject}",
    )

    display_num = str(spec.page_number)
    add_el(
        "page_num_badge",
        ElementType.DECORATIVE_SHAPE,
        "Page Numbers",
        w_mm - m_right - 18,
        h_mm - 19.8,
        18,
        6.5,
        ElementStyle(fill=primary, border_radius=3.2),
    )
    add_el(
        "page_number",
        ElementType.PAGE_NUMBER,
        "Page Numbers",
        w_mm - m_right - 18,
        h_mm - 18.7,
        18,
        5.0,
        ElementStyle(
            font_family=b_font,
            font_size=8.5,
            font_weight="bold",
            line_height=1.1,
            text_align="center",
            color=_contrast_text_color(primary),
        ),
        content=f"{display_num}",
    )

    # Interior usable vertical zone: y = 33mm .. 270mm (237mm total)
    if pt in (PageType.INTRODUCTION, PageType.LEARNING_OBJECTIVES, PageType.PREFACE):
        y_cur = 34.0
        welcome_txt = str(content_data.get("welcome_text", "")).strip()
        welcome_h = max(18.0, min(46.0, _measure_text_height_mm(welcome_txt, content_w, b_size, 1.68) + 3.0))
        add_el(
            "welcome_text",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left,
            y_cur,
            content_w,
            welcome_h,
            ElementStyle(font_family=b_font, font_size=b_size, font_weight=b_weight, line_height=1.68, color="#1E293B"),
            content=welcome_txt,
        )
        y_cur += welcome_h + 7.0

        objs = content_data.get("objectives", [])
        obj_text = "\n".join([f"-   {o}" for o in objs[:5]])
        obj_h = max(32.0, min(68.0, _measure_text_height_mm(obj_text, content_w - 8.0, 10.5, 1.68) + 12.0))
        add_el(
            "objectives_accent",
            ElementType.DECORATIVE_SHAPE,
            "Decorative Elements",
            m_left,
            y_cur,
            1.8,
            obj_h,
            ElementStyle(fill=primary, border_radius=1.0),
        )
        add_el(
            "objectives_heading",
            ElementType.HEADING,
            "Headings",
            m_left + 5.5,
            y_cur,
            content_w - 6.0,
            6.5,
            ElementStyle(font_family=h_font, font_size=9.5, font_weight="bold", color=primary),
            content="LEARNING OBJECTIVES",
        )
        add_el(
            "objectives_list",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left + 5.5,
            y_cur + 7.5,
            content_w - 6.0,
            obj_h - 8.0,
            ElementStyle(font_family=b_font, font_size=10.5, line_height=1.58, color="#1E293B"),
            content=obj_text,
        )
        y_cur += obj_h + 7.0

        tip_txt = f"Study Tip: {content_data.get('tip_box', '')}"
        tip_h = max(16.0, min(26.0, _measure_text_height_mm(tip_txt, content_w - 2 * pad_x - 2.0, 10, 1.4) + 7.0))
        if svg_markup or asset:
            ill_h = min(74.0, max(44.0, 270.0 - tip_h - 6.0 - y_cur))
            add_el(
                "intro_ill",
                ElementType.ILLUSTRATION,
                "Illustrations",
                m_left,
                y_cur,
                content_w,
                ill_h,
                ElementStyle(border_radius=4.0),
                asset_id=asset.asset_id if asset else None,
                asset_path=asset.relative_path if asset else None,
                el_svg=svg_markup,
            )
            y_cur += ill_h + 6.0

        add_el(
            "tip_box",
            ElementType.RECTANGLE,
            "Decorative Elements",
            m_left,
            y_cur,
            content_w,
            tip_h,
            ElementStyle(fill=theme["surface_alt"], stroke="none", border_radius=3.0),
        )
        add_el(
            "tip_accent",
            ElementType.DECORATIVE_SHAPE,
            "Decorative Elements",
            m_left,
            y_cur,
            2.0,
            tip_h,
            ElementStyle(fill=secondary, border_radius=1.0),
        )
        add_el(
            "tip_text",
            ElementType.TEXT,
            "Body Text",
            m_left + pad_x + 2.0,
            y_cur + pad_y,
            content_w - 2 * pad_x - 2.0,
            tip_h - 2 * pad_y,
            ElementStyle(font_family=b_font, font_size=10, font_weight="bold", line_height=1.4, color="#78350F"),
            content=tip_txt,
        )

    # Dynamic multi-variant flow for EXPLANATION pages (rotates layout per page_number)
    elif pt == PageType.EXPLANATION:
        y_cur = 33.0
        has_ill = bool(svg_markup or asset)
        variant = spec.page_number % 3 if has_ill else 0
        paras = content_data.get("paragraphs", [])
        body = "\n\n".join(str(p) for p in paras[:3])
        vocab = content_data.get("vocabulary", [])
        vocab_lines = "\n".join(
            [f"•   {v.get('term', '')}: {v.get('definition', '')}" for v in vocab[:3]]
        )
        fact_txt = f"Did You Know?  {content_data['did_you_know']}" if content_data.get("did_you_know") else ""

        if variant in (1, 2):
            gap_col = 7.0
            ill_w = 74.0
            txt_w = content_w - ill_w - gap_col
            ill_x = m_left if variant == 1 else m_left + txt_w + gap_col
            txt_x = m_left + ill_w + gap_col if variant == 1 else m_left

            ill_h = 74.0
            add_el(
                "concept_ill",
                ElementType.ILLUSTRATION,
                "Illustrations",
                ill_x,
                y_cur,
                ill_w,
                ill_h,
                ElementStyle(border_radius=4.0),
                asset_id=asset.asset_id if asset else None,
                asset_path=asset.relative_path if asset else None,
                el_svg=svg_markup,
            )

            body_h = min(150.0, max(44.0, _measure_text_height_mm(body, txt_w, b_size, 1.65) + 4.0))
            add_el(
                "explanation_body",
                ElementType.PARAGRAPH,
                "Body Text",
                txt_x,
                y_cur,
                txt_w,
                body_h,
                ElementStyle(font_family=b_font, font_size=b_size, font_weight=b_weight, line_height=1.65, color="#1E293B"),
                content=body,
            )

            # Place Key Words under the shorter side or left/right balance
            vocab_w = ill_w if variant == 1 else txt_w
            vocab_x = ill_x if variant == 1 else txt_x
            vocab_y = y_cur + (ill_h + 7.0 if variant == 1 else body_h + 7.0)
            vocab_h = max(28.0, min(68.0, _measure_text_height_mm(vocab_lines, vocab_w - 6.0, 9.8, 1.55) + 10.0))
            add_el(
                "vocab_accent",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                vocab_x,
                vocab_y,
                1.8,
                vocab_h,
                ElementStyle(fill=primary, border_radius=1.0),
            )
            add_el(
                "vocab_badge_txt",
                ElementType.TEXT,
                "Headings",
                vocab_x + 5.0,
                vocab_y,
                vocab_w - 5.5,
                6.0,
                ElementStyle(font_family=h_font, font_size=9.5, font_weight="bold", color=primary),
                content="KEY WORDS",
            )
            add_el(
                "vocab_text",
                ElementType.PARAGRAPH,
                "Body Text",
                vocab_x + 5.0,
                vocab_y + 7.0,
                vocab_w - 5.5,
                vocab_h - 8.0,
                ElementStyle(font_family=b_font, font_size=9.8, line_height=1.55, color="#0F172A"),
                content=vocab_lines,
            )

            fact_w = txt_w if variant == 1 else ill_w
            fact_x = txt_x if variant == 1 else ill_x
            fact_y = y_cur + (body_h + 7.0 if variant == 1 else ill_h + 7.0)
            fact_h = max(20.0, min(42.0, _measure_text_height_mm(fact_txt, fact_w - 2 * pad_x - 2.0, 9.6, 1.48) + 8.0))
            add_el(
                "fact_box",
                ElementType.RECTANGLE,
                "Decorative Elements",
                fact_x,
                fact_y,
                fact_w,
                fact_h,
                ElementStyle(fill=theme["surface_alt"], stroke="none", border_radius=3.0),
            )
            add_el(
                "fact_accent",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                fact_x,
                fact_y,
                2.0,
                fact_h,
                ElementStyle(fill=secondary, border_radius=1.0),
            )
            add_el(
                "fact_text",
                ElementType.TEXT,
                "Body Text",
                fact_x + pad_x + 2.0,
                fact_y + pad_y,
                fact_w - 2 * pad_x - 2.0,
                fact_h - 2 * pad_y,
                ElementStyle(font_family=b_font, font_size=9.6, font_weight="bold", line_height=1.48, color="#78350F"),
                content=fact_txt,
            )
            bottom_y = max(vocab_y + vocab_h, fact_y + fact_h) + 7.0
            _add_bottom_filler(bottom_y, "Try It Yourself! — Quick Practice & Notes", kind="notes")
        else:
            if has_ill:
                ill_h = 68.0
                add_el(
                    "concept_ill",
                    ElementType.ILLUSTRATION,
                    "Illustrations",
                    m_left,
                    y_cur,
                    content_w,
                    ill_h,
                    ElementStyle(border_radius=4.0),
                    asset_id=asset.asset_id if asset else None,
                    asset_path=asset.relative_path if asset else None,
                    el_svg=svg_markup,
                )
                y_cur += ill_h + 5.0

            vocab_h = max(24.0, min(48.0, _measure_text_height_mm(vocab_lines, content_w - 8.0, 10.0, 1.6) + 9.0))
            fact_h = max(18.0, min(28.0, _measure_text_height_mm(fact_txt, content_w - 2 * pad_x - 2.0, 9.8, 1.48) + 7.0))
            max_body_h = max(32.0, (270.0 - vocab_h - fact_h - 14.0) - y_cur)
            body_h = min(max_body_h, max(28.0, _measure_text_height_mm(body, content_w, b_size, 1.68) + 3.0))

            add_el(
                "explanation_body",
                ElementType.PARAGRAPH,
                "Body Text",
                m_left,
                y_cur,
                content_w,
                body_h,
                ElementStyle(font_family=b_font, font_size=b_size, font_weight=b_weight, line_height=1.68, color="#1E293B"),
                content=body,
            )
            y_cur += body_h + 7.0

            add_el(
                "vocab_accent",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                m_left,
                y_cur,
                1.8,
                vocab_h,
                ElementStyle(fill=primary, border_radius=1.0),
            )
            add_el(
                "vocab_badge_txt",
                ElementType.TEXT,
                "Headings",
                m_left + 5.5,
                y_cur,
                content_w - 6.0,
                6.0,
                ElementStyle(font_family=h_font, font_size=9.5, font_weight="bold", color=primary),
                content="KEY WORDS",
            )
            add_el(
                "vocab_text",
                ElementType.PARAGRAPH,
                "Body Text",
                m_left + 5.5,
                y_cur + 7.0,
                content_w - 6.0,
                vocab_h - 8.0,
                ElementStyle(font_family=b_font, font_size=10.0, line_height=1.5, color="#0F172A"),
                content=vocab_lines,
            )
            y_cur += vocab_h + 6.0

            add_el(
                "fact_box",
                ElementType.RECTANGLE,
                "Decorative Elements",
                m_left,
                y_cur,
                content_w,
                fact_h,
                ElementStyle(fill=theme["surface_alt"], stroke="none", border_radius=3.0),
            )
            add_el(
                "fact_accent",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                m_left,
                y_cur,
                2.0,
                fact_h,
                ElementStyle(fill=secondary, border_radius=1.0),
            )
            add_el(
                "fact_text",
                ElementType.TEXT,
                "Body Text",
                m_left + pad_x + 2.0,
                y_cur + pad_y,
                content_w - 2 * pad_x - 2.0,
                fact_h - 2 * pad_y,
                ElementStyle(font_family=b_font, font_size=9.8, font_weight="bold", line_height=1.42, color="#78350F"),
                content=fact_txt,
            )
            _add_bottom_filler(y_cur + fact_h + 6.0, "Try It Yourself! — Quick Practice & Notes", kind="notes")

    elif pt in (PageType.SCIENTIFIC_DIAGRAM, PageType.PROCESS_DIAGRAM):
        add_el(
            "diagram_intro",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left,
            33,
            content_w,
            16,
            ElementStyle(font_family=b_font, font_size=11, line_height=1.4, color="#1E293B"),
            content=str(content_data.get("intro", "")),
        )
        add_el(
            "main_diagram",
            ElementType.SVG_DIAGRAM,
            "Diagrams",
            m_left,
            52,
            content_w,
            174,
            ElementStyle(),
            asset_id=asset.asset_id if asset else None,
            asset_path=asset.relative_path if asset else None,
            el_svg=svg_markup,
            structured_data=content_data.get("diagram"),
        )
        add_el(
            "diagram_takeaway_bg",
            ElementType.RECTANGLE,
            "Decorative Elements",
            m_left,
            236,
            content_w,
            32,
            ElementStyle(fill=theme["surface_color"], stroke=primary, stroke_width=0.65, border_radius=3.0),
        )
        add_el(
            "diagram_takeaway",
            ElementType.TEXT,
            "Body Text",
            m_left + pad_x,
            236 + pad_y,
            content_w - 2 * pad_x,
            24,
            ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", line_height=1.4, color=primary),
            content=f"Key Takeaway: {content_data.get('takeaway', '')}",
        )

    elif pt == PageType.STORY:
        y_cur = 33.0
        has_ill = bool(svg_markup or asset)
        story_variant = spec.page_number % 2 if has_ill else 0
        story_paras = content_data.get("paragraphs", [])
        story_txt = "\n\n".join(str(p) for p in story_paras)
        moral_txt = f"Story Lesson: {content_data.get('moral', '')}"

        if story_variant == 1:
            gap_col = 7.0
            ill_w = 74.0
            txt_w = content_w - ill_w - gap_col
            story_h = min(158.0, max(48.0, _measure_text_height_mm(story_txt, txt_w, b_size, 1.68) + 4.0))
            add_el(
                "story_body",
                ElementType.PARAGRAPH,
                "Body Text",
                m_left,
                y_cur,
                txt_w,
                story_h,
                ElementStyle(font_family=b_font, font_size=b_size, font_weight=b_weight, line_height=1.68, color="#1E293B"),
                content=story_txt,
            )
            ill_x = m_left + txt_w + gap_col
            ill_h = 80.0
            add_el(
                "story_ill",
                ElementType.ILLUSTRATION,
                "Illustrations",
                ill_x,
                y_cur,
                ill_w,
                ill_h,
                ElementStyle(border_radius=4.0),
                asset_id=asset.asset_id if asset else None,
                asset_path=asset.relative_path if asset else None,
                el_svg=svg_markup,
            )
            moral_y = y_cur + ill_h + 7.0
            moral_h = max(18.0, min(36.0, _measure_text_height_mm(moral_txt, ill_w - 2 * pad_x - 2.0, 9.6, 1.45) + 8.0))
            add_el(
                "moral_bg",
                ElementType.RECTANGLE,
                "Decorative Elements",
                ill_x,
                moral_y,
                ill_w,
                moral_h,
                ElementStyle(fill=theme["surface_alt"], stroke="none", border_radius=3.0),
            )
            add_el(
                "moral_accent",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                ill_x,
                moral_y,
                2.0,
                moral_h,
                ElementStyle(fill=secondary, border_radius=1.0),
            )
            add_el(
                "moral_text",
                ElementType.TEXT,
                "Body Text",
                ill_x + pad_x + 2.0,
                moral_y + pad_y,
                ill_w - 2 * pad_x - 2.0,
                moral_h - 2 * pad_y,
                ElementStyle(font_family=b_font, font_size=9.6, font_weight="bold", line_height=1.45, color="#78350F"),
                content=moral_txt,
            )
            bottom_y = max(y_cur + story_h, moral_y + moral_h) + 7.0
            _add_bottom_filler(bottom_y, "Write Your Own Story Example!", kind="notes")
        else:
            if has_ill:
                ill_h = 72.0
                add_el(
                    "story_ill",
                    ElementType.ILLUSTRATION,
                    "Illustrations",
                    m_left,
                    y_cur,
                    content_w,
                    ill_h,
                    ElementStyle(border_radius=4.0),
                    asset_id=asset.asset_id if asset else None,
                    asset_path=asset.relative_path if asset else None,
                    el_svg=svg_markup,
                )
                y_cur += ill_h + 5.0
            moral_h = max(16.0, min(26.0, _measure_text_height_mm(moral_txt, content_w - 2 * pad_x - 2.0, 9.8, 1.42) + 7.0))
            max_story_h = max(54.0, 270.0 - moral_h - 8.0 - y_cur)
            story_h = min(max_story_h, max(36.0, _measure_text_height_mm(story_txt, content_w, b_size, 1.7) + 3.0))
            add_el(
                "story_body",
                ElementType.PARAGRAPH,
                "Body Text",
                m_left,
                y_cur + 1.0,
                content_w,
                story_h - 2.0,
                ElementStyle(font_family=b_font, font_size=b_size, font_weight=b_weight, line_height=1.7, color="#1E293B"),
                content=story_txt,
            )
            y_cur += story_h + 6.0
            add_el(
                "moral_bg",
                ElementType.RECTANGLE,
                "Decorative Elements",
                m_left,
                y_cur,
                content_w,
                moral_h,
                ElementStyle(fill=theme["surface_alt"], stroke="none", border_radius=3.0),
            )
            add_el(
                "moral_accent",
                ElementType.DECORATIVE_SHAPE,
                "Decorative Elements",
                m_left,
                y_cur,
                2.0,
                moral_h,
                ElementStyle(fill=secondary, border_radius=1.0),
            )
            add_el(
                "moral_text",
                ElementType.TEXT,
                "Body Text",
                m_left + pad_x + 2.0,
                y_cur + pad_y,
                content_w - 2 * pad_x - 2.0,
                moral_h - 2 * pad_y,
                ElementStyle(font_family=b_font, font_size=9.8, font_weight="bold", line_height=1.42, color="#78350F"),
                content=moral_txt,
            )
            _add_bottom_filler(y_cur + moral_h + 6.0, "Write Your Own Story Example!", kind="notes")

    elif pt in (PageType.MCQ, PageType.QUIZ, PageType.ASSESSMENT):
        instr_txt = str(content_data.get("instructions", "Read each question carefully and circle the correct option."))
        instr_h = max(10.0, min(20.0, _measure_text_height_mm(instr_txt, content_w, 10.5, 1.45) + 3.0))
        add_el(
            "mcq_instructions",
            ElementType.TEXT,
            "Body Text",
            m_left,
            33,
            content_w,
            instr_h,
            ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", line_height=1.45, color=primary),
            content=instr_txt,
        )
        questions = content_data.get("questions", [])[:4]
        letters = ["A", "B", "C", "D"]
        y_cursor = 33.0 + instr_h + 4.0
        mcq_variant = spec.page_number % 2 if len(questions) >= 2 else 0

        if mcq_variant == 1:
            col_gap = 8.0
            col_w = (content_w - col_gap) / 2.0
            for row_start in range(0, len(questions), 2):
                pair = questions[row_start : row_start + 2]
                row_heights = []
                row_texts = []
                for offset, q in enumerate(pair):
                    q_num = row_start + offset + 1
                    opts = q.get("options", [])
                    q_lines = [f"{q_num}.  {q.get('question', f'Question {q_num}')}"]
                    for o_idx, opt in enumerate(opts[:4]):
                        q_lines.append(f"   ({letters[o_idx]})  {opt}")
                    qt = "\n".join(q_lines)
                    row_texts.append(qt)
                    row_heights.append(max(36.0, min(68.0, _measure_text_height_mm(qt, col_w - 2.0, 10.0, 1.58) + 4.0)))
                row_h = max(row_heights)
                if y_cursor + row_h > 266.0:
                    break
                for offset, q in enumerate(pair):
                    q_num = row_start + offset + 1
                    cx = m_left + (0 if offset == 0 else col_w + col_gap)
                    add_el(
                        f"mcq_q_{q_num}",
                        ElementType.MCQ,
                        "Activities",
                        cx,
                        y_cursor,
                        col_w,
                        row_h,
                        ElementStyle(font_family=b_font, font_size=10.0, line_height=1.58, color="#0F172A"),
                        content=row_texts[offset],
                        structured_data=q,
                    )
                y_cursor += row_h + 8.0
                if row_start + 2 < len(questions) and y_cursor < 264.0:
                    add_el(
                        f"mcq_rule_{row_start}",
                        ElementType.LINE,
                        "Decorative Elements",
                        m_left,
                        y_cursor - 4.0,
                        content_w,
                        0.4,
                        ElementStyle(stroke="#E2E8F0", stroke_width=0.4),
                    )
            _add_bottom_filler(y_cursor + 2.0, "Scratch Pad — Show Your Working", kind="notes")
        else:
            for q_idx, q in enumerate(questions):
                opts = q.get("options", [])
                q_lines = [f"{q_idx + 1}.  {q.get('question', f'Question {q_idx + 1}')}"]
                for o_idx, opt in enumerate(opts[:4]):
                    q_lines.append(f"      ({letters[o_idx]})  {opt}")
                q_text = "\n".join(q_lines)
                q_h = max(30.0, min(54.0, _measure_text_height_mm(q_text, content_w - 4.0, 10.5, 1.62) + 4.0))
                if y_cursor + q_h > 266.0:
                    break
                add_el(
                    f"mcq_q_{q_idx + 1}",
                    ElementType.MCQ,
                    "Activities",
                    m_left + 1.0,
                    y_cursor,
                    content_w - 2.0,
                    q_h,
                    ElementStyle(font_family=b_font, font_size=10.5, line_height=1.62, color="#0F172A"),
                    content=q_text,
                    structured_data=q,
                )
                y_cursor += q_h + 8.0
                if q_idx < len(questions) - 1 and y_cursor + 2.0 < 266.0:
                    add_el(
                        f"mcq_rule_{q_idx + 1}",
                        ElementType.LINE,
                        "Decorative Elements",
                        m_left,
                        y_cursor - 4.0,
                        content_w,
                        0.4,
                        ElementStyle(stroke="#E2E8F0", stroke_width=0.4),
                    )
            _add_bottom_filler(y_cursor + 2.0, "Scratch Pad — Show Your Working", kind="notes")

    elif pt == PageType.MATCHING:
        add_el(
            "match_instr",
            ElementType.TEXT,
            "Body Text",
            m_left,
            32,
            content_w,
            9,
            ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", color=primary),
            content=f"Part A — Matching: {content_data.get('matching_instructions', 'Draw a line to match each item on the left to its pair on the right.')}",
        )
        left_items = content_data.get("left_items", [])
        right_items = content_data.get("right_items", [])
        row_h = 19.0
        row_step = 22.0
        for idx, item in enumerate(left_items[:4]):
            y = 44 + idx * row_step
            add_el(
                f"match_left_box_{idx}",
                ElementType.RECTANGLE,
                "Activities",
                m_left,
                y,
                62,
                row_h,
                ElementStyle(fill="#F0FDF4", stroke=primary, stroke_width=0.55, border_radius=2.5),
            )
            add_el(
                f"match_left_{idx}",
                ElementType.ACTIVITY,
                "Activities",
                m_left + 3.5,
                y + 3.0,
                55,
                row_h - 5.0,
                ElementStyle(font_family=b_font, font_size=10, font_weight="bold", line_height=1.25, color="#0F172A"),
                content=str(item),
            )
            add_el(
                f"match_dot_l_{idx}",
                ElementType.CIRCLE,
                "Activities",
                m_left + 64.5,
                y + row_h / 2 - 2.0,
                4,
                4,
                ElementStyle(fill=primary),
            )
        for idx, item in enumerate(right_items[:4]):
            y = 44 + idx * row_step
            add_el(
                f"match_dot_r_{idx}",
                ElementType.CIRCLE,
                "Activities",
                m_left + 88.5,
                y + row_h / 2 - 2.0,
                4,
                4,
                ElementStyle(fill=secondary),
            )
            add_el(
                f"match_right_box_{idx}",
                ElementType.RECTANGLE,
                "Activities",
                m_left + 95,
                y,
                content_w - 95,
                row_h,
                ElementStyle(fill="#FEFCE8", stroke=secondary, stroke_width=0.55, border_radius=2.5),
            )
            add_el(
                f"match_right_{idx}",
                ElementType.ACTIVITY,
                "Activities",
                m_left + 98.5,
                y + 2.5,
                content_w - 102,
                row_h - 4.5,
                ElementStyle(font_family=b_font, font_size=9.3, line_height=1.25, color="#0F172A"),
                content=str(item),
            )

        color_instr = str(content_data.get("coloring_instructions", "")).strip()
        if color_instr or svg_markup or asset:
            add_el(
                "color_instr",
                ElementType.TEXT,
                "Body Text",
                m_left,
                136,
                content_w,
                9,
                ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", color=primary),
                content=f"Part B — Activity: {color_instr or 'Color or illustrate the matching pairs below.'}",
            )
            add_el(
                "coloring_scene",
                ElementType.ILLUSTRATION,
                "Illustrations",
                m_left,
                148,
                content_w,
                120,
                ElementStyle(),
                asset_id=asset.asset_id if asset else None,
                asset_path=asset.relative_path if asset else None,
                el_svg=svg_markup,
            )

    elif pt == PageType.COLORING:
        color_instr = str(
            content_data.get("coloring_instructions")
            or content_data.get("instructions")
            or "Follow the color key and bring the illustration below to life!"
        ).strip()
        add_el(
            "color_instr_bg",
            ElementType.RECTANGLE,
            "Decorative Elements",
            m_left,
            32,
            content_w,
            16,
            ElementStyle(fill=theme["surface_color"], stroke=primary, stroke_width=0.6, border_radius=3.0),
        )
        add_el(
            "color_instr",
            ElementType.TEXT,
            "Body Text",
            m_left + pad_x,
            36,
            content_w - 2 * pad_x,
            10,
            ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", line_height=1.35, color=primary),
            content=color_instr,
        )
        add_el(
            "coloring_scene",
            ElementType.ILLUSTRATION,
            "Illustrations",
            m_left,
            54,
            content_w,
            214,
            ElementStyle(border_radius=4.0),
            asset_id=asset.asset_id if asset else None,
            asset_path=asset.relative_path if asset else None,
            el_svg=svg_markup,
        )

    elif pt == PageType.REVISION:
        summary_points = content_data.get("summary_points", [])
        rev_txt = "\n\n".join([f"{i + 1}.  {pt_text}" for i, pt_text in enumerate(summary_points[:6])])
        self_chk = str(content_data.get("self_check", "Self-Check: Can you explain each key concept above in your own words and give one real-world example?"))
        tip_h = max(18.0, min(30.0, _measure_text_height_mm(self_chk, content_w - 2 * pad_x - 2.0, 10.2, 1.45) + 8.0))
        rev_h = min(266.0 - tip_h - 56.0, max(40.0, _measure_text_height_mm(rev_txt, content_w - 2.0, 11.0, 1.6) + 4.0))
        add_el(
            "rev_heading",
            ElementType.HEADING,
            "Headings",
            m_left,
            34,
            content_w,
            8,
            ElementStyle(font_family=h_font, font_size=12.5, font_weight="bold", color=primary),
            content="Quick Revision — Remember These Key Points",
        )
        add_el(
            "rev_rule",
            ElementType.LINE,
            "Decorative Elements",
            m_left,
            43,
            content_w,
            0.5,
            ElementStyle(stroke=primary, stroke_width=0.6),
        )
        add_el(
            "rev_bullets",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left + 1.0,
            48,
            content_w - 2.0,
            rev_h,
            ElementStyle(font_family=b_font, font_size=11.0, line_height=1.6, color="#1E293B"),
            content=rev_txt,
        )
        tip_y = 48.0 + rev_h + 8.0
        add_el(
            "rev_tip_bg",
            ElementType.RECTANGLE,
            "Decorative Elements",
            m_left,
            tip_y,
            content_w,
            tip_h,
            ElementStyle(fill="#FFFBEB", stroke="none", border_radius=3.0),
        )
        add_el(
            "rev_tip_accent",
            ElementType.DECORATIVE_SHAPE,
            "Decorative Elements",
            m_left,
            tip_y,
            2.0,
            tip_h,
            ElementStyle(fill=secondary, border_radius=1.0),
        )
        add_el(
            "rev_tip_text",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left + pad_x + 2.0,
            tip_y + pad_y,
            content_w - 2 * pad_x - 2.0,
            tip_h - 2 * pad_y,
            ElementStyle(font_family=b_font, font_size=10.2, font_weight="bold", line_height=1.45, color="#78350F"),
            content=self_chk,
        )
        _add_bottom_filler(tip_y + tip_h + 6.0, "My Learning Progress", kind="checklist")

    elif pt == PageType.ANSWER_KEY:
        ak = content_data.get("answer_key", {})
        mcq_ans = ak.get("mcq", [])
        match_ans = ak.get("matching", [])
        lines: List[str] = ["Multiple-Choice Answers:", ""]
        for item in mcq_ans:
            lines.append(f"   •  Q{item.get('question_num')}:  {item.get('answer')}")
        if match_ans:
            lines.append("")
            lines.append("")
            lines.append("Matching Answers:")
            lines.append("")
            for pair in match_ans:
                lines.append(f"   •  {pair.get('left')}  ->  {pair.get('right')}")

        add_el(
            "ak_heading",
            ElementType.HEADING,
            "Headings",
            m_left,
            34,
            content_w,
            8,
            ElementStyle(font_family=h_font, font_size=12.5, font_weight="bold", color=primary),
            content="Answer Key",
        )
        add_el(
            "ak_rule",
            ElementType.LINE,
            "Decorative Elements",
            m_left,
            43,
            content_w,
            0.5,
            ElementStyle(stroke=primary, stroke_width=0.6),
        )
        ak_txt = "\n".join(lines)
        ak_h = min(196.0, max(40.0, _measure_text_height_mm(ak_txt, content_w - 2.0, 10.8, 1.8) + 4.0))
        add_el(
            "ak_body",
            ElementType.PARAGRAPH,
            "Activities",
            m_left + 1.0,
            48,
            content_w - 2.0,
            ak_h,
            ElementStyle(font_family=b_font, font_size=10.8, line_height=1.8, color="#0F172A"),
            content=ak_txt,
        )
        _add_bottom_filler(48.0 + ak_h + 10.0, "Parent & Teacher Check", kind="score")

    elif pt == PageType.TABLE_OF_CONTENTS:
        toc_txt = str(content_data.get("toc_text", "")).strip()
        if toc_txt:
            add_el(
                "toc_body",
                ElementType.PARAGRAPH,
                "Body Text",
                m_left + 2,
                40,
                content_w - 4,
                220,
                ElementStyle(font_family=b_font, font_size=11.5, line_height=1.85, color="#0F172A"),
                content=toc_txt,
            )

    elif pt == PageType.WORD_SEARCH:
        add_el(
            "ws_instr",
            ElementType.TEXT,
            "Body Text",
            m_left,
            33,
            content_w,
            9,
            ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", color=primary),
            content=str(content_data.get("instructions", "Find and circle all the hidden words in the grid below.")),
        )
        grid = content_data.get("grid", [])
        grid_text = "\n".join(["   ".join(row) for row in grid]) if grid else "E N V I R O N M E N T"
        add_el(
            "ws_grid_box",
            ElementType.RECTANGLE,
            "Activities",
            m_left + 12,
            45,
            content_w - 24,
            132,
            ElementStyle(fill="#FFFFFF", stroke=primary, stroke_width=0.8, border_radius=4.0),
        )
        add_el(
            "ws_grid",
            ElementType.ACTIVITY,
            "Activities",
            m_left + 16,
            52,
            content_w - 32,
            118,
            ElementStyle(font_family="Courier New", font_size=13, font_weight="bold", line_height=1.65, text_align="center", color="#0F172A"),
            content=grid_text,
        )
        words = content_data.get("words", [])
        add_el(
            "ws_bank_box",
            ElementType.RECTANGLE,
            "Activities",
            m_left,
            184,
            content_w,
            82,
            ElementStyle(fill=theme["surface_color"], stroke=primary, stroke_width=0.55, border_radius=3.5),
        )
        add_el(
            "ws_bank_txt",
            ElementType.PARAGRAPH,
            "Activities",
            m_left + pad_x,
            190,
            content_w - 2 * pad_x,
            70,
            ElementStyle(font_family=b_font, font_size=11, font_weight="bold", line_height=1.6, color="#0F172A"),
            content="Word Bank:\n" + "   •   ".join(str(w).upper() for w in words),
        )

    elif pt in (PageType.FILL_BLANKS, PageType.TRUE_FALSE):
        add_el(
            "act_instr",
            ElementType.TEXT,
            "Body Text",
            m_left,
            33,
            content_w,
            9,
            ElementStyle(font_family=b_font, font_size=10.5, font_weight="bold", color=primary),
            content=str(content_data.get("instructions", "Complete each item carefully.")),
        )
        items = content_data.get("items", [])[:6]
        y_cur = 46.0
        item_h = 33.0
        for idx, it in enumerate(items, start=1):
            prompt_str = str(it.get("prompt", it) if isinstance(it, dict) else it)
            add_el(
                f"act_box_{idx}",
                ElementType.RECTANGLE,
                "Activities",
                m_left,
                y_cur,
                content_w,
                item_h,
                ElementStyle(fill="#F8FAFC", stroke="#CBD5E1", stroke_width=0.5, border_radius=3.0),
            )
            suffix = "     [ True ]   [ False ]" if pt == PageType.TRUE_FALSE else ""
            add_el(
                f"act_txt_{idx}",
                ElementType.ACTIVITY,
                "Activities",
                m_left + pad_x,
                y_cur + pad_y,
                content_w - 2 * pad_x,
                item_h - 2 * pad_y,
                ElementStyle(font_family=b_font, font_size=10.5, line_height=1.45, color="#0F172A"),
                content=f"{idx}. {prompt_str}{suffix}",
            )
            y_cur += item_h + 4.0

    elif pt == PageType.BACK_COVER:
        blurb_txt = str(content_data.get("blurb", f"Explore {book.config.title} — designed for ages {book.config.age_group}."))
        blurb_h = max(32.0, min(82.0, _measure_text_height_mm(blurb_txt, content_w - 2 * pad_x, 11.5, 1.55) + 12.0))
        add_el(
            "back_summary_card",
            ElementType.RECTANGLE,
            "Decorative Elements",
            m_left,
            36,
            content_w,
            blurb_h,
            ElementStyle(fill=theme["surface_color"], stroke=primary, stroke_width=0.6, border_radius=4.0),
        )
        add_el(
            "back_summary_txt",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left + pad_x,
            42,
            content_w - 2 * pad_x,
            blurb_h - 10.0,
            ElementStyle(font_family=b_font, font_size=11.5, line_height=1.55, color="#1E293B"),
            content=blurb_txt,
        )
        outcomes = content_data.get("outcomes", [])
        out_txt = "What Learners Gain:\n" + "\n".join(f"•  {o}" for o in outcomes[:4])
        out_y = 36.0 + blurb_h + 8.0
        out_h = max(36.0, min(78.0, _measure_text_height_mm(out_txt, content_w - 2 * pad_x, 10.5, 1.55) + 12.0))
        add_el(
            "back_outcomes_card",
            ElementType.RECTANGLE,
            "Decorative Elements",
            m_left,
            out_y,
            content_w,
            out_h,
            ElementStyle(fill="#F8FAFC", stroke="#CBD5E1", stroke_width=0.55, border_radius=4.0),
        )
        add_el(
            "back_outcomes_txt",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left + pad_x,
            out_y + 6.0,
            content_w - 2 * pad_x,
            out_h - 10.0,
            ElementStyle(font_family=b_font, font_size=10.5, line_height=1.55, color="#0F172A"),
            content=out_txt,
        )
        # Barcode / Publisher Footer Box
        add_el(
            "back_barcode_box",
            ElementType.RECTANGLE,
            "Decorative Elements",
            w_mm - m_right - 56,
            222,
            56,
            36,
            ElementStyle(fill="#FFFFFF", stroke="#94A3B8", stroke_width=0.6, border_radius=2.5),
        )
        add_el(
            "back_barcode_txt",
            ElementType.TEXT,
            "Body Text",
            w_mm - m_right - 54,
            234,
            52,
            16,
            ElementStyle(font_family="Courier New", font_size=9, text_align="center", color="#475569"),
            content="ISBN / BARCODE\n||||||||||||||||||||",
        )

    else:
        paras = content_data.get("paragraphs", [spec.content_description])
        add_el(
            "generic_box",
            ElementType.RECTANGLE,
            "Decorative Elements",
            m_left,
            34,
            content_w,
            234,
            ElementStyle(fill="#F8FAFC", stroke="#CBD5E1", stroke_width=0.5, border_radius=3.0),
        )
        add_el(
            "generic_body",
            ElementType.PARAGRAPH,
            "Body Text",
            m_left + pad_x,
            34 + pad_y,
            content_w - 2 * pad_x,
            224,
            ElementStyle(font_family=b_font, font_size=b_size, font_weight=b_weight, line_height=1.55, color="#1E293B"),
            content="\n\n".join(str(p) for p in paras),
        )

    preferred_layout = (
        (content_data or {}).get("_preferred_layout")
        or getattr(spec, "preferred_layout", None)
        or "auto"
    )
    return PageData(
        page_id=page_id,
        book_id=book.book_id,
        page_number=spec.page_number,
        display_page_number=display_num,
        page_type=pt,
        title=spec.title,
        chapter=spec.chapter,
        story_id=getattr(spec, "story_id", None),
        dimensions=dims,
        background={"color": bg_color},
        theme_id=book.config.theme_id,
        elements=elements,
        content_data=content_data,
        metadata={
            "preferred_layout": preferred_layout,
            "border_style": getattr(book.config, "border_style", "modern_editorial") or "modern_editorial",
        },
    )
