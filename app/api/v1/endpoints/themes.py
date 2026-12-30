from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.dependencies import get_storage
from app.services.design.themes import (
    BORDER_STYLES,
    FONTS_LIBRARY,
    GRADE_OPTIONS,
    SUBJECT_CATALOG,
    SUBJECT_OPTIONS,
    THEMES,
    default_typography_dict,
)
from app.services.storage.base import ProjectStorage

router = APIRouter(tags=["design"])


class ApplyThemeRequest(BaseModel):
    theme_id: str


@router.get("/themes")
def list_themes():
    return list(THEMES.values())


@router.get("/fonts")
def list_fonts():
    return FONTS_LIBRARY


@router.get("/borders")
def list_borders():
    return BORDER_STYLES


@router.get("/design-catalog")
def get_design_catalog(grade: str = "Grade 3", heading_font: str = "Poppins", body_font: str = "Segoe UI"):
    return {
        "grades": GRADE_OPTIONS,
        "subjects": SUBJECT_OPTIONS,
        "subject_catalog": SUBJECT_CATALOG,
        "logo_positions": ["footer", "top_left", "top_right", "bottom_left", "bottom_right"],
        "typography_defaults": default_typography_dict(grade=grade, heading_font=heading_font, body_font=body_font),
    }


@router.post("/books/{book_id}/apply-theme")
def apply_theme(
    book_id: str,
    payload: ApplyThemeRequest,
    storage: ProjectStorage = Depends(get_storage),
):
    book = storage.get_book(book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    if payload.theme_id not in THEMES:
        raise HTTPException(status_code=400, detail="Unknown theme_id")
    theme = THEMES[payload.theme_id]
    book.config.theme_id = payload.theme_id
    book.config.primary_color = theme["primary_color"]
    book.config.secondary_color = theme["secondary_color"]
    book.config.heading_font = theme["heading_font"]
    book.config.body_font = theme["body_font"]
    return storage.update_book(book)
