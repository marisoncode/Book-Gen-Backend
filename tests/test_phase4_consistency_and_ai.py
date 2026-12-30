import asyncio
from pathlib import Path
import sys

import pymupdf
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.book import BookBible, BookConfig, BookProject, SourceAnalysis
from app.services.ai.base import AIProviderError, TextAIProvider
from app.services.ai.manager import AIService
from app.services.assets.asset_manager import _build_art_directed_prompt
from app.services.book.planner import analyze_book_source
from app.services.book.reference_analyzer import extract_pdf_styles_deterministic
from app.services.content.answer_verifier import solve_simple_math, verify_mcq_answers
from app.services.content.readability import check_grade_level, rewrite_for_grade_level


def _make_book(book_id: str = "p4_book") -> BookProject:
    return BookProject(
        book_id=book_id,
        config=BookConfig(
            title="Grade 2 Science",
            subject="Science",
            grade="Grade 2",
            age_group="7-8 years",
            language="English",
            ai_provider="local",
        ),
    )


def test_pymupdf_deterministic_pdf_extraction_and_clamping():
    doc = pymupdf.open()
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((56, 72), "My Fun Book", fontsize=22, color=(0.1, 0.5, 0.3))
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((45, 60), "Multiple Choice Quiz", fontsize=14, color=(0.1, 0.5, 0.3))
    p2.insert_text((45, 95), "A) Sun  B) Moon  C) Star", fontsize=12, color=(0.1, 0.1, 0.1))
    pdf_bytes = doc.tobytes()
    doc.close()

    styles = extract_pdf_styles_deterministic(pdf_bytes)
    assert styles["provider"] == "pymupdf"
    assert styles["recommended_orientation"] == "portrait"
    assert 8.0 <= styles["margin_top_mm"] <= 25.0
    assert 8.0 <= styles["margin_inner_mm"] <= 25.0
    assert 10.0 <= styles["body_font_size"] <= 18.0
    assert "quiz" in styles["per_page_type_styles"]
    assert styles["primary_color"].startswith("#")


def test_book_bible_generated_and_injected_in_illustration_prompt():
    book = _make_book()
    analysis = asyncio.run(analyze_book_source(book, "Plants need sunlight, water, and soil to grow."))
    assert analysis.book_bible is not None
    assert analysis.book_bible.tone
    assert analysis.book_bible.illustration_style_prefix

    book.analysis = analysis
    art_prompt = _build_art_directed_prompt(book, "lesson", "A child watering a seedling")
    assert analysis.book_bible.illustration_style_prefix in art_prompt


def test_ai_manager_pinning_repair_retry_and_backoff():
    class _Schema(BaseModel):
        title: str
        count: int

    class _FakeRepairProvider(TextAIProvider):
        provider_id = "gemini"

        def __init__(self):
            self.calls = 0

        def is_configured(self) -> bool:
            return True

        async def generate_json(self, prompt: str, system_prompt: str = "", temperature: float = 0.4):
            self.calls += 1
            if self.calls == 1:
                raise AIProviderError("rate limited", retryable=True, retry_after=0.01)
            if self.calls == 2:
                return {"title": "Missing count"}  # fails Pydantic validation -> triggers repair retry
            return {"title": "Fixed", "count": 3}

    mgr = AIService()
    fake = _FakeRepairProvider()
    mgr.providers["gemini"] = fake
    mgr._min_interval_sec["gemini"] = 0.0

    res, pid = asyncio.run(
        mgr.generate_json_with_fallback(
            "Make JSON",
            preferred="gemini",
            book_id="pin_book_1",
            schema_model=_Schema,
        )
    )
    assert pid == "gemini"
    assert res == {"title": "Fixed", "count": 3}
    assert fake.calls == 3  # 1st 429 -> backoff -> 2nd invalid schema -> repair retry -> 3rd valid
    assert mgr.get_pinned_provider("pin_book_1") == "gemini"


def test_grade_level_check_and_rewrite():
    long_text = (
        "Photosynthetic organisms utilize chlorophyll pigments within specialized chloroplasts "
        "to systematically convert electromagnetic radiation into storable chemical energy "
        "through a complex pedagogical methodology."
    )
    chk = check_grade_level(long_text, grade="Grade 2", age_group="7-8 years")
    assert chk["ok"] is False
    assert len(chk["long_sentences"]) >= 1

    rewritten = asyncio.run(
        rewrite_for_grade_level(long_text, grade="Grade 2", age_group="7-8 years", preferred_provider="local")
    )
    assert len(rewritten) > 10
    assert rewritten != long_text


def test_mcq_math_and_independent_verifier():
    assert solve_simple_math("What is 7 × 6?") == 42.0
    questions = [
        {
            "question": "What is 7 × 6?",
            "options": ["36", "42", "48", "49"],
            "correct_index": 0,  # intentionally wrong
            "explanation": "wrong",
        }
    ]
    fixed = asyncio.run(verify_mcq_answers(questions, preferred_provider="local"))
    assert fixed[0]["correct_index"] == 1
