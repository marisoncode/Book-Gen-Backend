from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class CharacterSpec(BaseModel):
    name: str
    species: str = ""
    descriptor: str = ""


class SceneModel(BaseModel):
    scene_number: int = 1
    paragraphs: List[str] = Field(default_factory=list)
    image_prompt: str = ""
    characters_present: List[str] = Field(default_factory=list)


class StoryModel(BaseModel):
    number: int
    title: str
    theme: str = ""
    scenes: List[SceneModel] = Field(default_factory=list)
    lesson: str = ""


class ParsedBookModel(BaseModel):
    title: str
    subtitle: str = ""
    author: str = ""
    age_group: str = "6-8"
    characters: List[CharacterSpec] = Field(default_factory=list)
    stories: List[StoryModel] = Field(default_factory=list)


# --- 50-page deterministic script specification models ---

class ProductionSpec(BaseModel):
    trim: str = "8.5 x 8.5 inch"
    body_font: str = "Poppins"
    body_pt: int = 24
    line_pt: int = 34
    heading_pt: int = 40
    palette: Dict[str, str] = Field(default_factory=lambda: {
        "sunshine_yellow": "#FFD54F",
        "sky_blue": "#81D4FA",
        "leaf_green": "#81C784",
        "coral": "#FF8A65",
        "soft_cream": "#FFF8E1",
        "navy_text": "#1F3A5F",
    })
    style: str = "flat, soft, rounded shapes, thick friendly outlines, no scary elements"


class LayoutRule(BaseModel):
    text_position: str = "bottom"  # top | bottom | center
    max_lines: int = 4
    font_pt: int = 24
    full_bleed: bool = False
    title_banner: bool = False


class ScriptPageModel(BaseModel):
    number: int
    section: str
    role: str = ""
    story_no: Optional[int] = None
    story_title: str = ""
    theme: str = ""
    heading: str = ""
    text_blocks: List[str] = Field(default_factory=list)
    illustration_brief: str = ""
    characters: List[str] = Field(default_factory=list)
    layout: LayoutRule = Field(default_factory=LayoutRule)
    learning_point: str = ""
    end_mark: str = ""


class ParsedScriptBook(BaseModel):
    title: str
    subtitle: str = ""
    age_group: str = "3-5"
    production_spec: ProductionSpec = Field(default_factory=ProductionSpec)
    pages: List[ScriptPageModel] = Field(default_factory=list)
