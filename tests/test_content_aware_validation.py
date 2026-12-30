import sys
from pathlib import Path
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.book import BookConfig, BookProject, PageData, PageType
from app.services.storage.base import ProjectStorage
from app.services.validation.validator import validate_book_project


class _TestStorage(ProjectStorage):
    def __init__(self, root: Path):
        self.root = root
        self.books = {}
        self.pages = {}
        self.reports = {}

    def get_project_dir(self, book_id: str) -> Path:
        d = self.root / book_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def save_book(self, book: BookProject) -> None:
        self.books[book.book_id] = book

    def get_book(self, book_id: str):
        return self.books.get(book_id)

    def list_books(self):
        return list(self.books.values())

    def delete_book(self, book_id: str) -> None:
        self.books.pop(book_id, None)

    def save_page(self, page: PageData) -> None:
        self.pages.setdefault(page.book_id, {})[page.page_id] = page

    def get_page(self, book_id: str, page_id: str):
        return self.pages.get(book_id, {}).get(page_id)

    def list_pages(self, book_id: str):
        return sorted(self.pages.get(book_id, {}).values(), key=lambda p: p.page_number)

    def save_validation_report(self, report) -> None:
        self.reports[report.book_id] = report

    def get_validation_report(self, book_id: str):
        return self.reports.get(book_id)

    def create_book(self, book): return book
    def update_book(self, book): return book
    def delete_page(self, book_id, page_id): pass
    def save_outline(self, outline): pass
    def get_outline(self, book_id): return None
    def save_asset_metadata(self, asset): pass
    def list_assets(self, book_id): return []
    def delete_asset(self, book_id, asset_id): pass


def test_content_aware_validation_catches_bugs(tmp_path: Path):
    storage = _TestStorage(tmp_path)
    book = BookProject(book_id="val_bug", config=BookConfig(title="Test Book"))
    storage.save_book(book)

    pages = [
        PageData(page_id="p1", book_id="val_bug", page_number=1, page_type=PageType.COVER, title="Cover"),
        PageData(
            page_id="p2",
            book_id="val_bug",
            page_number=2,
            page_type=PageType.EXPLANATION,
            title="Copyright",
            content_data={"paragraphs": ["Welcome to our book! Learning objectives are listed below."]},
        ),
        PageData(
            page_id="p3",
            book_id="val_bug",
            page_number=3,
            page_type=PageType.TABLE_OF_CONTENTS,
            title="Contents",
            content_data={"entries": [{"title": "Copyright"}, {"title": "Story 1"}]},
        ),
        PageData(
            page_id="p4",
            book_id="val_bug",
            page_number=4,
            page_type=PageType.STORY,
            title="Story 1",
            content_data={"paragraphs": ["Once upon a time a brave little rabbit hopped into the sunny meadow."]},
        ),
        PageData(
            page_id="p5",
            book_id="val_bug",
            page_number=5,
            page_type=PageType.STORY,
            title="Story 2",
            content_data={"paragraphs": ["Once upon a time a brave little rabbit hopped into the sunny meadow."]},
        ),
    ]
    for p in pages:
        storage.save_page(p)

    # Create a stale 2-page PDF in exports/book.pdf when book has 5 pages
    pdf_path = storage.get_project_dir("val_bug") / "exports" / "book.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    w.add_blank_page(width=595, height=842)
    with open(pdf_path, "wb") as f:
        w.write(f)

    report = validate_book_project(storage, book)
    err_codes = {e.code for e in report.critical_errors}
    warn_codes = {w.code for w in report.warnings}

    assert "TITLE_CONTENT_MISMATCH" in err_codes
    assert "TOC_INVALID_ENTRY" in warn_codes
    assert "DUPLICATE_PAGE_CONTENT" in warn_codes
    assert "STALE_PDF_EXPORT" in warn_codes


def test_copyright_page_gets_copyright_text_and_cover_breaks():
    import asyncio
    from app.schemas.book import OutlinePageSpec, SourceAnalysis
    from app.services.content.generator import generate_page_content
    from app.services.rendering.html_book_renderer import render_full_book_html

    book = BookProject(book_id="copy_t", config=BookConfig(title="My Book", author="Jane Doe", publisher="Acme Press"))
    spec = OutlinePageSpec(page_number=2, page_type=PageType.EXPLANATION, title="Copyright", content_description="Copyright page")
    res = asyncio.run(generate_page_content(book, SourceAnalysis(summary="", key_concepts=[]), spec))
    joined = " ".join(res.get("paragraphs", [])).lower()
    assert "all rights reserved" in joined
    assert "welcome" not in joined

    html = render_full_book_html(book, [
        PageData(page_id="p1", book_id="copy_t", page_number=1, page_type=PageType.COVER, title="My Book"),
        PageData(page_id="p2", book_id="copy_t", page_number=2, page_type=PageType.EXPLANATION, title="Intro"),
    ])
    assert "break-after: page" in html
    assert "page-break-after: always" in html
