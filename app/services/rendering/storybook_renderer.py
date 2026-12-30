from __future__ import annotations

import html
from datetime import datetime
from typing import Any, Dict, List

from app.schemas.story_book import ParsedBookModel
from app.services.design.storybook_layout import StoryPageSpec


def _e(val: str) -> str:
    return html.escape(val or "", quote=True)


def _to_roman(n: int) -> str:
    vals = [(10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
    res = []
    for v, sym in vals:
        while n >= v:
            res.append(sym)
            n -= v
    return "".join(res)


def _compute_page_numbers(specs: List[StoryPageSpec]) -> Dict[int, str]:
    """Assigns Roman numerals to front matter and Arabic numerals from Story 1 onward."""
    nums: Dict[int, str] = {}
    roman_idx = 1
    arabic_idx = 1
    for sp in specs:
        if not sp.show_page_number:
            nums[sp.page_index] = ""
        elif sp.roman_numeral:
            nums[sp.page_index] = _to_roman(roman_idx)
            roman_idx += 1
        else:
            nums[sp.page_index] = str(arabic_idx)
            arabic_idx += 1
    return nums


def render_storybook_html(
    book: ParsedBookModel,
    specs: List[StoryPageSpec],
    age_preset: Dict[str, Any],
    page_size: Dict[str, Any],
    theme: Dict[str, Any],
    images_by_prompt: Dict[str, str] | None = None,
) -> str:
    images = images_by_prompt or {}
    w_in = page_size.get("width_in", 8.5)
    h_in = page_size.get("height_in", 8.5)
    margins = page_size.get("margins_in", {"inner": 0.8, "outer": 0.6, "top": 0.7, "bottom": 0.7})
    body_pt = age_preset.get("body_pt", 19)
    line_h = age_preset.get("line_height", 1.6)

    primary = theme.get("primary_color", "#1F3A5F")
    secondary = theme.get("secondary_color", "#FF8A65")
    surface = theme.get("surface_color", "#FFF8E1")
    h_font = theme.get("typography", {}).get("heading_font", "Fredoka")
    b_font = theme.get("typography", {}).get("body_font", "Poppins")

    page_nums = _compute_page_numbers(specs)

    # Build TOC entries (one per story + Meet the Friends + The End)
    toc_entries: List[tuple[str, str]] = []
    seen_stories = set()
    for sp in specs:
        pnum = page_nums.get(sp.page_index, "")
        if sp.kind == "meet_friends" and pnum:
            toc_entries.append(("Meet the Friends", pnum))
        elif sp.kind == "story" and sp.story_number not in seen_stories:
            seen_stories.add(sp.story_number)
            toc_entries.append((f"Story {sp.story_number}: {sp.story_title}", pnum))
        elif sp.kind == "end":
            toc_entries.append(("The End", pnum or "—"))

    css = f"""
    @page {{ size: {w_in}in {h_in}in; margin: 0; }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0; padding: 0;
      font-family: "{_e(b_font)}", "Poppins", "Segoe UI", sans-serif;
      font-size: {body_pt}pt;
      line-height: {line_h};
      color: #1E293B;
      background: #F1F5F9;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .sb-page {{
      width: {w_in}in;
      height: {h_in}in;
      background: #FFFFFF;
      margin: 12px auto;
      padding: {margins['top']}in {margins['outer']}in {margins['bottom']}in {margins['inner']}in;
      display: grid;
      grid-template-rows: auto 1fr auto;
      gap: 0.18in;
      position: relative;
      overflow: hidden;
      page-break-after: always;
    }}
    .sb-running-header {{
      display: flex; justify-content: space-between;
      font-size: 9.5pt; color: #64748B;
      border-bottom: 1px solid {primary}22;
      padding-bottom: 4pt;
    }}
    .sb-footer {{
      display: flex; justify-content: flex-end;
      font-size: 10pt; font-weight: 700; color: {primary};
    }}
    .sb-grid-img-top {{ display: grid; grid-template-rows: 1fr auto; gap: 0.2in; height: 100%; }}
    .sb-grid-txt-top {{ display: grid; grid-template-rows: auto 1fr; gap: 0.2in; height: 100%; }}
    .sb-img-slot {{
      width: 100%; height: 100%; min-height: 2.5in;
      border-radius: 12px; overflow: hidden;
      background: {surface};
      display: flex; align-items: center; justify-content: center;
    }}
    .sb-img-slot img {{
      width: 100%; height: 100%; object-fit: contain;
    }}
    .sb-prose p {{ margin: 0 0 0.45em 0; orphans: 3; widows: 3; }}
    .sb-opener {{
      display: grid; grid-template-rows: auto 1fr; gap: 0.2in; height: 100%; text-align: center;
    }}
    .sb-story-label {{
      font-size: 11pt; font-weight: 700; text-transform: uppercase; letter-spacing: 0.08em; color: {secondary};
    }}
    .sb-story-title {{
      font-family: "{_e(h_font)}", sans-serif; font-size: 30pt; line-height: 1.15; color: {primary}; margin: 4pt 0;
    }}
    .sb-lesson-box {{
      background: {surface}; border-left: 4px solid {secondary};
      padding: 10pt 14pt; border-radius: 8px; font-size: 14pt; margin-top: 8pt;
    }}
    .sb-toc-row {{
      display: flex; align-items: baseline; gap: 8pt; margin-bottom: 8pt; font-size: 15pt;
    }}
    .sb-toc-dots {{ flex: 1; border-bottom: 1.5px dotted #CBD5E1; }}
    @media print {{
      body {{ background: #FFFFFF; }}
      .sb-page {{ margin: 0; box-shadow: none; }}
    }}
    """

    pages_html: List[str] = []
    for sp in specs:
        pnum = page_nums.get(sp.page_index, "")
        img_src = images.get(sp.image_prompt, "")
        img_tag = f'<img src="{_e(img_src)}" alt="" />' if img_src else '<span style="color:#94A3B8;font-size:11pt">Illustration</span>'

        header = ""
        if sp.kind == "story" and sp.template != "chapter_opener":
            header = f'<div class="sb-running-header"><span>{_e(book.title)}</span><span>{_e(sp.story_title)}</span></div>'
        else:
            header = "<div></div>"

        footer = f'<div class="sb-footer">{_e(pnum)}</div>' if pnum else "<div></div>"

        if sp.kind == "cover":
            author_line = f'<div style="font-size:14pt;color:#475569">{_e(book.author)}</div>' if book.author else ""
            body = f"""
            <div style="display:grid;grid-template-rows:auto 1fr auto;gap:0.2in;height:100%;text-align:center">
              <div>
                <h1 style="font-family:'{_e(h_font)}',sans-serif;font-size:40pt;color:{primary};margin:0">{_e(book.title)}</h1>
                <div style="font-size:16pt;color:{secondary};margin-top:6pt">{_e(book.subtitle)}</div>
              </div>
              <div class="sb-img-slot">{img_tag}</div>
              {author_line}
            </div>
            """
        elif sp.kind == "copyright":
            year = datetime.now().year
            pub = _e(book.author) if book.author else "Independent Edition"
            body = f"""
            <div style="display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;font-size:11pt;color:#475569;gap:10pt">
              <div style="font-weight:700;color:{primary}">{_e(book.title)}</div>
              <div>Copyright © {year} {pub}. All rights reserved.</div>
              <div>No part of this publication may be reproduced without written permission.</div>
            </div>
            """
        elif sp.kind == "toc":
            rows = "".join(
                f'<div class="sb-toc-row"><span>{_e(t)}</span><span class="sb-toc-dots"></span><span>{_e(n)}</span></div>'
                for t, n in toc_entries
            )
            body = f"""
            <div>
              <h2 style="font-family:'{_e(h_font)}',sans-serif;font-size:28pt;color:{primary};margin:0 0 18pt 0">Table of Contents</h2>
              {rows}
            </div>
            """
        elif sp.template == "chapter_opener":
            paras = "".join(f"<p>{_e(p)}</p>" for p in sp.paragraphs)
            body = f"""
            <div class="sb-opener">
              <div>
                <div class="sb-story-label">Story {sp.story_number}</div>
                <h2 class="sb-story-title">{_e(sp.story_title)}</h2>
                <div style="width:60pt;height:3pt;background:{secondary};margin:8pt auto;border-radius:2px"></div>
              </div>
              <div class="sb-grid-img-top">
                <div class="sb-img-slot">{img_tag}</div>
                <div class="sb-prose" style="text-align:left">{paras}</div>
              </div>
            </div>
            """
        elif sp.template == "text_top_image_bottom":
            paras = "".join(f"<p>{_e(p)}</p>" for p in sp.paragraphs)
            body = f'<div class="sb-grid-txt-top"><div class="sb-prose">{paras}</div><div class="sb-img-slot">{img_tag}</div></div>'
        elif sp.template == "story_end":
            paras = "".join(f"<p>{_e(p)}</p>" for p in sp.paragraphs)
            lesson_html = f'<div class="sb-lesson-box"><strong>Lesson:</strong> {_e(sp.lesson)}</div>' if sp.lesson else ""
            body = f"""
            <div class="sb-grid-img-top">
              <div class="sb-img-slot">{img_tag}</div>
              <div>
                <div class="sb-prose">{paras}</div>
                {lesson_html}
                <div style="text-align:center;color:{secondary};font-size:14pt;margin-top:6pt">★ &nbsp; The End &nbsp; ★</div>
              </div>
            </div>
            """
        else:
            paras = "".join(f"<p>{_e(p)}</p>" for p in sp.paragraphs)
            body = f'<div class="sb-grid-img-top"><div class="sb-img-slot">{img_tag}</div><div class="sb-prose">{paras}</div></div>'

        pages_html.append(f'<section class="sb-page">{header}<main style="min-height:0;height:100%">{body}</main>{footer}</section>')

    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{css}</style></head><body>{''.join(pages_html)}</body></html>"


def render_script_book_html(
    parsed: "ParsedScriptBook",
    page_size: Dict[str, Any] | None = None,
    theme: Dict[str, Any] | None = None,
    images_by_page: Dict[int, str] | None = None,
    book: Any = None,
    settings: Any = None,
) -> str:
    """Renders a ParsedScriptBook (1 script page = 1 printed page) using DesignSettings."""
    from pathlib import Path
    from urllib.parse import quote_plus
    from app.schemas.story_book import ParsedScriptBook  # noqa: F401
    from app.services.design.border_generator import build_border_inner_svg
    from app.services.design.design_settings import DesignSettings

    s = settings if settings is not None else DesignSettings()
    images = images_by_page or {}
    w_in = s.width_in
    h_in = s.height_in
    primary = s.primary_color
    secondary = s.secondary_color
    heading_font = s.heading_font
    body_font = s.body_font
    heading_weight = s.heading_weight
    body_weight = s.body_weight
    text_align = s.text_alignment
    frame_radius = {
        "rectangle": "0px",
        "circle": "999px",
        "arch": "999px 999px 16px 16px",
    }.get(s.image_frame_shape, "16px")
    char_emojis = {
        "binny": "🐰", "ellie": "🐘", "chintu": "🐒", "leo": "🦁",
        "tara": "🐢", "pip": "🦜", "dolly": "🦆", "mimi": "🐭",
        "owl": "🦉", "duck": "🦆", "rabbit": "🐰", "monkey": "🐒",
    }

    gf_links = "".join(
        f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family={quote_plus(f)}:wght@400;600;700;800&display=swap" />'
        for f in dict.fromkeys([heading_font, body_font])
        if f
    )

    css = f"""
    @page {{ size: {w_in}in {h_in}in; margin: 0; }}
    * {{ box-sizing: border-box; }}
    html, body {{ margin: 0; padding: 0; font-family: "{body_font}", sans-serif; font-weight: {body_weight}; color: {primary}; background: #E2E8F0; }}
    .fb-page {{
      width: {w_in}in; height: {h_in}in; position: relative; overflow: hidden;
      background: #FFFFFF; margin: 12px auto; page-break-after: always;
    }}
    .fb-border-svg {{
      position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none; z-index: 4;
    }}
    .fb-bg {{
      position: absolute; inset: 0.35in; width: calc(100% - 0.7in); height: calc(100% - 0.7in);
      border-radius: {frame_radius}; object-fit: cover; z-index: 1;
    }}
    .fb-placeholder {{
      position: absolute; left: 0.6in; right: 0.6in; height: 42%; border-radius: {frame_radius}; z-index: 1;
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8pt;
    }}
    .fb-placeholder.at-bottom {{ bottom: 0.6in; }}
    .fb-placeholder.at-top {{ top: 0.6in; }}
    .fb-placeholder.at-top.has-banner {{ top: 1.35in; }}
    .fb-fullpage {{
      position: absolute; inset: 0.75in; z-index: 3;
      display: flex; flex-direction: column; justify-content: flex-start; gap: 14pt;
      font-family: "{body_font}", sans-serif; font-weight: {body_weight};
      text-align: {text_align}; color: {primary};
    }}
    .fb-fullpage.is-cover {{
      justify-content: center; align-items: center; text-align: center;
    }}
    .fb-panel {{
      position: absolute; left: 0.6in; right: 0.6in; z-index: 3;
      background: #FFFFFF; border-radius: 20px; padding: 16px 20px;
      font-family: "{body_font}", sans-serif; font-weight: {body_weight};
      text-align: {text_align}; color: {primary};
      box-shadow: 0 6px 20px rgba(31,58,95,0.12);
    }}
    .fb-panel.is-top {{ top: 0.6in; }}
    .fb-panel.is-top.has-banner {{ top: 1.35in; }}
    .fb-panel.is-bottom {{ bottom: 0.6in; }}
    .fb-banner {{
      position: absolute; top: 0.5in; left: 0.8in; right: 0.8in; z-index: 3;
      font-family: "{heading_font}", sans-serif; color: #FFFFFF; text-align: center;
      padding: 8pt 18pt; border-radius: 999px; font-size: {s.heading_font_size}pt; font-weight: {heading_weight};
      box-shadow: 0 4px 12px rgba(0,0,0,0.12);
    }}
    .fb-pnum {{
      position: absolute; bottom: 0.35in; right: 0.42in; z-index: 6;
      width: 26pt; height: 26pt; border-radius: 999px;
      display: flex; align-items: center; justify-content: center;
      font-family: "{heading_font}", sans-serif; font-size: 12pt; font-weight: {heading_weight}; color: #FFFFFF;
    }}
    @media print {{ body {{ background: #FFFFFF; }} .fb-page {{ margin: 0; }} }}
    """

    pages_out: List[str] = []
    for p in parsed.pages:
        img_src = images.get(p.number, "")
        is_special = p.number in (1, 2, 3, 4, 5, 46, 47, 48, 49, 50) or not p.story_no
        has_banner = bool(p.layout.title_banner and p.story_title)
        pos_cls = ("is-top has-banner" if has_banner else "is-top") if p.layout.text_position == "top" else "is-bottom"

        if img_src:
            bg_tag = f'<img class="fb-bg" src="{_e(img_src)}" alt="" />'
        elif is_special:
            bg_tag = ""
        else:
            emoji = "✨"
            chars_low = " ".join(p.characters).lower()
            for k, em in char_emojis.items():
                if k in chars_low:
                    emoji = em
                    break
            ph_pos = "at-bottom" if p.layout.text_position == "top" else ("at-top has-banner" if has_banner else "at-top")
            bg_tag = (
                f'<div class="fb-placeholder {ph_pos}" style="background:#FFFFFF;border:2px dashed #CBD5E1">'
                f'<div style="font-size:48pt;line-height:1">{emoji}</div>'
                f'<div style="font-family:\'{heading_font}\',sans-serif;font-size:12pt;font-weight:700;color:#94A3B8">Illustration coming</div>'
                f'</div>'
            )

        if s.border_enabled and book is not None:
            inner_svg = build_border_inner_svg(book)
            border_div = f'<svg class="fb-border-svg" viewBox="0 0 {round(w_in * 72, 2)} {round(h_in * 72, 2)}" preserveAspectRatio="none">{inner_svg}</svg>' if inner_svg else ""
        else:
            border_div = ""

        if p.number == 1:
            text_html = (
                f'<div style="font-family:\'{heading_font}\',sans-serif;font-size:{max(s.heading_font_size, 32)}pt;line-height:1.15;font-weight:{heading_weight};text-align:center">{_e(parsed.title)}</div>'
                + (f'<div style="font-size:16pt;text-align:center;margin-top:8pt;color:{secondary};font-weight:700">{_e(parsed.subtitle)}</div>' if parsed.subtitle else "")
            )
            banner = ""
            lp = ""
        else:
            text_html = "".join(f"<div contenteditable='true' data-field='paragraph' data-index='{idx}' style='margin-bottom:6pt;outline:none'>{_e(tb)}</div>" for idx, tb in enumerate(p.text_blocks))
            banner = f'<div class="fb-banner" contenteditable="true" data-field="title" style="background:{primary};outline:none">{_e(p.story_title)}</div>' if has_banner else ""
            lp = f'<div contenteditable="true" data-field="learning_point" style="font-size:16pt;line-height:22pt;margin-top:8pt;color:{secondary};font-weight:700;outline:none">★ {_e(p.learning_point)}</div>' if (p.learning_point and p.story_no and "ending" in (p.role or "").lower()) else ""

        pnum = f'<div class="fb-pnum" style="background:{primary}">{p.number}</div>' if p.number not in (1, 2, 50) else ""
        if s.body_font_size is not None:
            page_pt, src = int(s.body_font_size), "ui"
        elif p.layout.font_pt:
            page_pt, src = int(p.layout.font_pt), "layout"
        else:
            page_pt, src = 18, "default"
        print(f"page {p.number}, type {p.role or p.section}, font_pt={page_pt}, source={src}")
        if is_special:
            top_pad = "1.4in" if has_banner else "0.75in"
            cover_cls = " is-cover" if p.number == 1 else ""
            panel_style = f"top:{top_pad};font-size:{page_pt}pt;line-height:{round(page_pt * 1.55)}pt"
            panel = f'<div class="fb-fullpage{cover_cls}" style="{panel_style}">{text_html}{lp}</div>' if (text_html or lp) else ""
        else:
            panel_style = f"border:3px solid {primary};font-size:{page_pt}pt;line-height:{round(page_pt * 1.42)}pt"
            panel = f'<div class="fb-panel {pos_cls}" style="{panel_style}">{text_html}{lp}</div>' if (text_html or lp) else ""
        pages_out.append(f'<section class="fb-page">{bg_tag}{border_div}{banner}{panel}{pnum}</section>')

    inline_js = """
    <script>
      document.addEventListener('blur', function(e) {
        if (!e.target || !e.target.isContentEditable) return;
        const page = e.target.closest('.fb-page');
        if (!page) return;
        const paras = Array.from(page.querySelectorAll('[data-field="paragraph"]')).map(el => el.innerText.trim());
        const titleEl = page.querySelector('[data-field="title"]');
        const lpEl = page.querySelector('[data-field="learning_point"]');
        window.parent.postMessage({
          type: 'inline-edit',
          paragraphs: paras,
          title: titleEl ? titleEl.innerText.trim() : undefined,
          learningPoint: lpEl ? lpEl.innerText.replace(/^★\\s*/, '').trim() : undefined
        }, '*');
      }, true);
    </script>
    """
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'>{gf_links}<style>{css}</style></head><body>{''.join(pages_out)}{inline_js}</body></html>"
