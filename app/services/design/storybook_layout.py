from __future__ import annotations

from typing import Any, Dict, List
from pydantic import BaseModel, Field

from app.schemas.story_book import ParsedBookModel


TEMPLATES = (
    "chapter_opener",
    "image_top_text_bottom",
    "text_top_image_bottom",
    "full_bleed_image_with_text_panel",
    "spread",
    "story_end",
    "text_only",
)


class StoryPageSpec(BaseModel):
    page_index: int
    kind: str  # cover | title | copyright | meet_friends | toc | story | end | back_cover
    template: str
    story_number: int = 0
    story_title: str = ""
    paragraphs: List[str] = Field(default_factory=list)
    image_prompt: str = ""
    lesson: str = ""
    show_page_number: bool = True
    roman_numeral: bool = False


def select_template_for_scene(
    is_first: bool,
    is_last: bool,
    age_preset: Dict[str, Any],
    prev_templates: List[str],
) -> str:
    if is_first:
        return "chapter_opener"
    if is_last:
        return "story_end"

    allowed = [
        t
        for t in age_preset.get("allowed_templates", ["image_top_text_bottom", "text_top_image_bottom"])
        if t not in ("chapter_opener", "story_end")
    ] or ["image_top_text_bottom"]

    # Never use the same template more than 2 pages in a row
    if len(prev_templates) >= 2 and prev_templates[-1] == prev_templates[-2]:
        filtered = [t for t in allowed if t != prev_templates[-1]]
        if filtered:
            return filtered[0]

    idx = len(prev_templates) % len(allowed)
    return allowed[idx]


def build_book_page_specs(
    book: ParsedBookModel,
    age_preset: Dict[str, Any],
) -> List[StoryPageSpec]:
    """
    Builds the canonical book structure:
    Cover > Title > Copyright > Meet the Friends > TOC > Stories > The End > Back Cover.
    """
    pages: List[StoryPageSpec] = []

    def add(kind: str, template: str, **kwargs: Any) -> None:
        pages.append(StoryPageSpec(page_index=len(pages) + 1, kind=kind, template=template, **kwargs))

    add("cover", "cover", story_title=book.title, show_page_number=False)
    add("title", "title", story_title=book.title, show_page_number=False)
    add("copyright", "copyright", story_title="Copyright", show_page_number=False)
    if book.characters:
        add("meet_friends", "meet_friends", story_title="Meet the Friends", show_page_number=True, roman_numeral=True)
    add("toc", "toc", story_title="Table of Contents", show_page_number=True, roman_numeral=True)

    prev_templates: List[str] = []
    for story in book.stories:
        total = len(story.scenes)
        for i, scene in enumerate(story.scenes):
            tpl = select_template_for_scene(
                is_first=(i == 0),
                is_last=(i == total - 1),
                age_preset=age_preset,
                prev_templates=prev_templates,
            )
            prev_templates.append(tpl)
            add(
                "story",
                tpl,
                story_number=story.number,
                story_title=story.title,
                paragraphs=scene.paragraphs,
                image_prompt=scene.image_prompt,
                lesson=story.lesson if i == total - 1 else "",
                show_page_number=True,
                roman_numeral=False,
            )

    add("end", "end", story_title="The End", show_page_number=False)
    add("back_cover", "back_cover", story_title=book.title, show_page_number=False)
    return pages


def choose_layout_by_text_length(text_blocks: List[str], max_lines: int = 4) -> str:
    """Chooses layout from measured text length rather than age_group."""
    words = sum(len((tb or "").split()) for tb in text_blocks)
    if words <= 45:
        return "story_page_full_bleed"
    if words <= 110:
        return "image_top_text_bottom"
    return "text_top_image_bottom"
