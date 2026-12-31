from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field  # pyright: ignore[reportMissingImports]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class InputMode(str, Enum):
    PROMPT = "prompt"
    SCRIPT = "script"
    PASTED = "pasted"
    UPLOAD = "upload"
    MULTI_UPLOAD = "multi_upload"


class BookStatus(str, Enum):
    DRAFT = "draft"
    ANALYZED = "analyzed"
    OUTLINED = "outlined"
    GENERATING = "generating"
    READY = "ready"
    VALIDATED = "validated"
    EXPORTED = "exported"
    ERROR = "error"


class PageType(str, Enum):
    COVER = "cover"
    INSIDE_COVER = "inside_cover"
    TITLE = "title"
    COPYRIGHT = "copyright"
    PREFACE = "preface"
    INTRODUCTION = "introduction"
    LEARNING_OBJECTIVES = "learning_objectives"
    TABLE_OF_CONTENTS = "table_of_contents"
    CHAPTER_OPENER = "chapter_opener"
    EXPLANATION = "explanation"
    STORY = "story"
    VOCABULARY = "vocabulary"
    FACT_SHEET = "fact_sheet"
    ILLUSTRATED_LEARNING = "illustrated_learning"
    SCIENTIFIC_DIAGRAM = "scientific_diagram"
    PROCESS_DIAGRAM = "process_diagram"
    COMPARISON = "comparison"
    TIMELINE = "timeline"
    MCQ = "mcq"
    MATCHING = "matching"
    FILL_BLANKS = "fill_blanks"
    TRUE_FALSE = "true_false"
    SHORT_ANSWER = "short_answer"
    WORD_SEARCH = "word_search"
    CROSSWORD = "crossword"
    COLORING = "coloring"
    LABEL_DIAGRAM = "label_diagram"
    DRAWING = "drawing"
    OBSERVATION = "observation"
    PUZZLE = "puzzle"
    REVISION = "revision"
    QUIZ = "quiz"
    ASSESSMENT = "assessment"
    ANSWER_KEY = "answer_key"
    GLOSSARY = "glossary"
    REFERENCES = "references"
    BACK_COVER = "back_cover"


class ElementType(str, Enum):
    TEXT = "text"
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    IMAGE = "image"
    ILLUSTRATION = "illustration"
    RECTANGLE = "rectangle"
    CIRCLE = "circle"
    LINE = "line"
    BORDER = "border"
    SVG_DIAGRAM = "svg_diagram"
    TABLE = "table"
    MCQ = "mcq"
    ACTIVITY = "activity"
    PAGE_NUMBER = "page_number"
    HEADER = "header"
    FOOTER = "footer"
    DECORATIVE_SHAPE = "decorative_shape"


class PageDimensions(BaseModel):
    width_mm: float = 210.0
    height_mm: float = 297.0
    orientation: str = "portrait"
    margin_top_mm: float = 16.0
    margin_bottom_mm: float = 16.0
    margin_inner_mm: float = 18.0
    margin_outer_mm: float = 16.0


class LogoPosition(str, Enum):
    FOOTER = "footer"
    TOP_LEFT = "top_left"
    TOP_RIGHT = "top_right"
    BOTTOM_LEFT = "bottom_left"
    BOTTOM_RIGHT = "bottom_right"


class LogoSettings(BaseModel):
    enabled: bool = True
    mode: str = "auto"  # "auto" | "manual"
    position: LogoPosition = LogoPosition.FOOTER
    show_on_cover: bool = True
    show_on_interior: bool = True
    custom_logo_path: str = ""
    height_mm: float = 10.5
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0


class TypographyElementStyle(BaseModel):
    font_family: Optional[str] = None
    font_size: Optional[float] = None
    font_weight: Optional[str] = None
    line_height: Optional[float] = None
    letter_spacing: Optional[float] = None  # in em/pt numeric, treated as em in CSS
    text_align: Optional[str] = None
    paragraph_spacing_mm: Optional[float] = None


class TypographySettings(BaseModel):
    # Cover typography
    cover_title: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    cover_subtitle: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    cover_meta: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    cover_author: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    # Chapter typography
    chapter_title: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    section_heading: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    subheading: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    # Body typography
    body: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    paragraph: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    bullet_list: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    numbered_list: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    # Educational content typography
    question: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    answer: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    math_expression: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    definition: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    activity: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    caption: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    table: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    # Page chrome typography
    header: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    footer: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    page_number: TypographyElementStyle = Field(default_factory=TypographyElementStyle)
    toc: TypographyElementStyle = Field(default_factory=TypographyElementStyle)


class BookConfig(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    subtitle: str = ""
    description: str = ""
    author: str = "AI Educational Book Studio"
    publisher: str = "AI Educational Book Studio"
    subject: str = "Science"
    topic: str = ""
    age_group: str = "auto"
    grade: str = "Grade 3"
    language: str = "English"
    page_count: int = Field(default=0, ge=0, le=200)
    page_size: str = "A4"
    dimensions: PageDimensions = Field(default_factory=PageDimensions)
    theme_id: str = "nature_workbook"
    profile_override: Optional[str] = None
    page_bg_color: str = "#FFFFFF"
    cover_style: str = "modern_bold"
    illustration_style: str = "Friendly educational illustrations"
    heading_font: str = "Fredoka"
    heading_font_size: float = 16.5
    heading_font_weight: str = "700"
    body_font: str = "Andika"
    body_font_size: float = 13.5
    body_font_weight: str = "normal"
    primary_color: str = "#1B7F5C"
    secondary_color: str = "#F59E0B"
    complexity: str = "age_appropriate"
    answers_in_separate_section: bool = True
    exclude_cover_numbering: bool = True
    footer_image_path: str = ""
    reference_blueprint: Dict[str, Any] = Field(default_factory=dict)
    ai_provider: str = "auto"
    image_provider: str = "auto"
    image_shape: str = "rounded"  # rounded | rectangle | circle | arch
    border_style: str = "classic_double"
    border_enabled: bool = True
    text_alignment: str = "left"  # left | center | justify
    layout_preference: str = "auto"
    activity_number_style: str = "square"  # square | circle | bold
    page_number_style: str = "square"  # square | circle | bold
    card_style: str = "left_accent"  # left_accent | full_border | soft_tint | dashed | none | divider | floating | tinted_flat | offset_pop | double_outline
    header_strip_style: str = "auto"  # auto | pencil | ruler | abacus | leaf_vine | scroll_ribbon | logic_blocks | none
    title_emoji_size: int = 30
    emoji_size: int = 26
    typography: Optional[TypographySettings] = None
    logo: LogoSettings = Field(default_factory=LogoSettings)


class BookCreateRequest(BaseModel):
    config: BookConfig
    input_mode: InputMode = InputMode.PROMPT
    prompt_text: str = ""
    script_text: str = ""


class BookUpdateRequest(BaseModel):
    config: Optional[BookConfig] = None
    prompt_text: Optional[str] = None
    script_text: Optional[str] = None
    status: Optional[BookStatus] = None


class SourceDocumentMeta(BaseModel):
    source_id: str
    filename: str
    file_type: str
    size_bytes: int
    extracted_chars: int
    uploaded_at: str
    headings: List[str] = Field(default_factory=list)
    preview: str = ""


class BookBible(BaseModel):
    tone: str = "Warm, playful, kid-friendly"
    reading_level: str = ""
    vocabulary_list: List[str] = Field(default_factory=list)
    characters: List[Dict[str, str]] = Field(default_factory=list)
    illustration_style_prefix: str = ""


class StructuredContentBlock(BaseModel):
    block_id: str
    block_type: str  # chapter | heading | subheading | paragraph | bullet_list | numbered_list | qa_pair | math | table | activity | definition | image_ref
    original_text: str = ""
    order_index: int = 0
    chapter_title: str = ""
    requires_illustration: bool = False
    illustration_hint: str = ""
    illustration_placement: str = "top"  # top | bottom | left | right | between | below_heading | card | full_width
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SourceAnalysis(BaseModel):
    main_topic: str = ""
    learning_objectives: List[str] = Field(default_factory=list)
    important_facts: List[str] = Field(default_factory=list)
    subtopics: List[str] = Field(default_factory=list)
    key_concepts: List[str] = Field(default_factory=list)
    characters: List[str] = Field(default_factory=list)
    vocabulary: List[Dict[str, str]] = Field(default_factory=list)
    existing_questions: List[str] = Field(default_factory=list)
    required_illustrations: List[str] = Field(default_factory=list)
    required_diagrams: List[str] = Field(default_factory=list)
    references: List[str] = Field(default_factory=list)
    must_preserve_content: List[str] = Field(default_factory=list)
    structured_blocks: List[StructuredContentBlock] = Field(default_factory=list)
    validation_flags: List[str] = Field(default_factory=list)
    summary: str = ""
    book_bible: Optional[BookBible] = None
    provider_used: str = "local"
    analyzed_at: str = Field(default_factory=utc_now_iso)


VALID_PAGE_LAYOUTS = ("hero_top", "split_2col", "text_focus", "activity_grid")


class OutlinePageSpec(BaseModel):
    page_number: int
    page_type: PageType
    title: str
    chapter: str = ""
    content_description: str = ""
    design_purpose: str = ""
    requires_illustration: bool = False
    requires_diagram: bool = False
    activity_type: Optional[str] = None
    preferred_layout: Optional[str] = None
    story_id: Optional[str] = None
    source_excerpt: Optional[str] = None


class BookOutline(BaseModel):
    book_id: str
    pages: List[OutlinePageSpec] = Field(default_factory=list)
    approved: bool = False
    approved_at: Optional[str] = None
    generated_at: str = Field(default_factory=utc_now_iso)
    provider_used: str = "local"


class ElementStyle(BaseModel):
    font_family: Optional[str] = None
    font_size: Optional[float] = None
    font_weight: Optional[str] = None
    line_height: Optional[float] = 1.4
    text_align: Optional[str] = "left"
    color: Optional[str] = "#1E293B"
    background_color: Optional[str] = None
    border_color: Optional[str] = None
    border_width: Optional[float] = 0.0
    border_radius: Optional[float] = 0.0
    padding: Optional[float] = 0.0
    opacity: float = 1.0
    fill: Optional[str] = None
    stroke: Optional[str] = None
    stroke_width: Optional[float] = None
    stroke_dasharray: Optional[str] = None


class PageElement(BaseModel):
    element_id: str
    element_type: ElementType
    layer_name: str = "Body Text"
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: float = 50.0
    height_mm: float = 20.0
    rotation: float = 0.0
    z_index: int = 1
    visible: bool = True
    locked: bool = False
    style: ElementStyle = Field(default_factory=ElementStyle)
    content: Optional[str] = None
    asset_id: Optional[str] = None
    asset_path: Optional[str] = None
    svg_markup: Optional[str] = None
    structured_data: Optional[Dict[str, Any]] = None


class BlockType(str, Enum):
    HEADING = "heading"
    SUBHEADING = "subheading"
    PARAGRAPH = "paragraph"
    BULLET_LIST = "bullet_list"
    NUMBERED_LIST = "numbered_list"
    IMAGE_SLOT = "image_slot"
    QUIZ_MCQ = "quiz_mcq"
    MATCHING = "matching"
    FILL_BLANK = "fill_blank"
    TRUE_FALSE = "true_false"
    WORD_SEARCH = "word_search"
    TABLE = "table"
    MATH_EXPRESSION = "math_expression"
    DEFINITION = "definition"
    CALLOUT = "callout"
    TOC_LIST = "toc_list"


class ContentBlock(BaseModel):
    """Coordinate-free content block for unified PageModel rendering and editing."""

    block_id: str
    block_type: BlockType
    slot: str = "main"  # e.g. "header", "main", "aside", "footer"
    slot_size: str = "md"  # "sm" | "md" | "lg" | "full"
    title: str = ""
    text: str = ""
    items: List[Any] = Field(default_factory=list)
    asset_id: Optional[str] = None
    asset_path: Optional[str] = None
    svg_markup: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)


class PageModel(BaseModel):
    """Unified coordinate-free page model used by AI planner, editor, preview, and PDF export."""

    page_id: str
    book_id: str
    page_number: int
    display_page_number: Optional[str] = None
    page_type: PageType
    template_id: str = "lesson"
    title: str = ""
    chapter: str = ""
    story_id: Optional[str] = None
    blocks: List[ContentBlock] = Field(default_factory=list)
    theme_id: str = "nature_workbook"
    profile_override: Optional[str] = None
    page_bg_color: str = "#FFFFFF"
    updated_at: str = Field(default_factory=utc_now_iso)


class PageData(BaseModel):
    page_id: str
    book_id: str
    page_number: int
    display_page_number: Optional[str] = None
    page_type: PageType
    template_id: str = ""
    title: str = ""
    chapter: str = ""
    story_id: Optional[str] = None
    dimensions: PageDimensions = Field(default_factory=PageDimensions)
    background: Dict[str, Any] = Field(default_factory=lambda: {"color": "#FFFFFF"})
    theme_id: str = "nature_workbook"
    profile_override: Optional[str] = None
    page_bg_color: str = "#FFFFFF"
    blocks: List[ContentBlock] = Field(default_factory=list)
    elements: List[PageElement] = Field(default_factory=list)
    content_data: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    locked: bool = False
    updated_at: str = Field(default_factory=utc_now_iso)


class AssetMetadata(BaseModel):
    asset_id: str
    book_id: str
    filename: str
    asset_type: str  # image, illustration, diagram, border
    source: str  # generated_ai, generated_svg, uploaded, reusable
    mime_type: str = "image/svg+xml"
    relative_path: str
    prompt: str = ""
    character_tag: Optional[str] = None
    approved: bool = True
    created_at: str = Field(default_factory=utc_now_iso)


class BookProject(BaseModel):
    book_id: str
    config: BookConfig
    input_mode: InputMode = InputMode.PROMPT
    prompt_text: str = ""
    script_text: str = ""
    status: BookStatus = BookStatus.DRAFT
    sources: List[SourceDocumentMeta] = Field(default_factory=list)
    analysis: Optional[SourceAnalysis] = None
    page_ids: List[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
    last_export_path: Optional[str] = None
    last_export_at: Optional[str] = None


class ValidationIssue(BaseModel):
    severity: str  # "critical", "warning", "info"
    category: str  # "content", "layout", "export"
    page_number: Optional[int] = None
    page_id: Optional[str] = None
    element_id: Optional[str] = None
    code: str
    message: str
    recommendation: str = ""


class ValidationReport(BaseModel):
    book_id: str
    passed: bool
    passed_checks: List[str] = Field(default_factory=list)
    warnings: List[ValidationIssue] = Field(default_factory=list)
    critical_errors: List[ValidationIssue] = Field(default_factory=list)
    checked_at: str = Field(default_factory=utc_now_iso)


class JobInfo(BaseModel):
    job_id: str
    book_id: str
    job_type: str
    status: str  # pending, running, completed, failed
    stage: str = ""
    progress_percent: int = 0
    message: str = ""
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)
