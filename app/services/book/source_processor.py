import csv
import io
import re
import uuid
from pathlib import Path
from typing import List, Tuple
from docx import Document
from openpyxl import load_workbook
from pypdf import PdfReader

from app.core.config import settings
from app.schemas.book import SourceDocumentMeta, utc_now_iso
from app.services.storage.base import ProjectStorage
from app.services.storage.json_storage import atomic_write_text

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".xlsx", ".csv"}


def validate_upload_filename(filename: str) -> str:
    safe_name = Path(filename).name
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file type {ext!r}. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
        )
    return safe_name


def extract_text_from_bytes(filename: str, data: bytes) -> Tuple[str, List[str]]:
    ext = Path(filename).suffix.lower()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise ValueError(f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.")
    if len(data) == 0:
        raise ValueError("Uploaded file is empty.")

    if ext == ".txt":
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1", errors="replace")
        headings = _detect_headings(text)
        return text.strip(), headings

    if ext == ".pdf":
        parts: List[str] = []
        try:
            import pymupdf

            doc = pymupdf.open(stream=data, filetype="pdf")
            try:
                for idx, page in enumerate(doc, start=1):
                    page_text = (page.get_text("text") or "").strip()
                    if page_text:
                        parts.append(f"--- Page {idx} ---\n{page_text}")
            finally:
                doc.close()
        except Exception:
            parts = []

        if not parts:
            reader = PdfReader(io.BytesIO(data))
            for idx, page in enumerate(reader.pages, start=1):
                page_text = (page.extract_text() or "").strip()
                if page_text:
                    parts.append(f"--- Page {idx} ---\n{page_text}")
        full_text = "\n\n".join(parts).strip()
        return full_text, _detect_headings(full_text)

    if ext == ".docx":
        import io

        doc = Document(io.BytesIO(data))
        lines: List[str] = []
        headings: List[str] = []
        for para in doc.paragraphs:
            t = para.text.strip()
            if not t:
                continue
            style_name = (para.style.name or "").lower() if para.style else ""
            if "heading" in style_name or "title" in style_name:
                headings.append(t)
                lines.append(f"## {t}")
            else:
                lines.append(t)
        for table in doc.tables:
            lines.append("\n[Table]")
            for row in table.rows:
                row_vals = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                lines.append(" | ".join(row_vals))
        full_text = "\n".join(lines).strip()
        if not headings:
            headings = _detect_headings(full_text)
        return full_text, headings

    if ext == ".csv":
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("latin-1", errors="replace")
        reader = csv.reader(io.StringIO(text))
        lines = [" | ".join(cell.strip() for cell in row) for row in reader if any(c.strip() for c in row)]
        full_text = "\n".join(lines).strip()
        return full_text, []

    if ext == ".xlsx":
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        parts: List[str] = []
        headings: List[str] = []
        for sheet_name in wb.sheetnames:
            headings.append(sheet_name)
            ws = wb[sheet_name]
            parts.append(f"## Sheet: {sheet_name}")
            for row in ws.iter_rows(values_only=True):
                vals = [str(c).strip() if c is not None else "" for c in row]
                if any(vals):
                    parts.append(" | ".join(vals))
        wb.close()
        full_text = "\n".join(parts).strip()
        return full_text, headings

    raise ValueError(f"Unsupported extension: {ext}")


def _detect_headings(text: str) -> List[str]:
    headings: List[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or len(s) > 90:
            continue
        if s.startswith("#"):
            headings.append(s.lstrip("# ").strip())
        elif re.match(r"^(Chapter|Unit|Lesson|Section|Topic)\s+\d+", s, re.IGNORECASE):
            headings.append(s)
        elif s.isupper() and len(s) >= 4:
            headings.append(s.title())
    return headings[:25]


def save_uploaded_source(
    storage: ProjectStorage,
    book_id: str,
    filename: str,
    data: bytes,
) -> Tuple[SourceDocumentMeta, str]:
    safe_name = validate_upload_filename(filename)
    extracted_text, headings = extract_text_from_bytes(safe_name, data)
    source_id = f"src_{uuid.uuid4().hex[:10]}"
    project_dir = storage.get_project_dir(book_id)
    source_dir = project_dir / "source"
    source_dir.mkdir(parents=True, exist_ok=True)

    raw_path = source_dir / f"{source_id}_{safe_name}"
    raw_path.write_bytes(data)

    txt_path = source_dir / f"{source_id}.txt"
    atomic_write_text(txt_path, extracted_text, backup=False)

    meta = SourceDocumentMeta(
        source_id=source_id,
        filename=safe_name,
        file_type=Path(safe_name).suffix.lower().lstrip("."),
        size_bytes=len(data),
        extracted_chars=len(extracted_text),
        uploaded_at=utc_now_iso(),
        headings=headings,
        preview=extracted_text[:400],
    )
    return meta, extracted_text


def load_all_source_texts(storage: ProjectStorage, book_id: str) -> str:
    book = storage.get_book(book_id)
    if not book:
        return ""
    parts: List[str] = []
    if book.prompt_text.strip():
        parts.append(f"[Prompt]\n{book.prompt_text.strip()}")
    if book.script_text.strip():
        parts.append(f"[Supplied Script / Content]\n{book.script_text.strip()}")
    project_dir = storage.get_project_dir(book_id)
    for src in book.sources:
        txt_file = project_dir / "source" / f"{src.source_id}.txt"
        if txt_file.exists():
            parts.append(f"[Uploaded Document: {src.filename}]\n{txt_file.read_text(encoding='utf-8')}")
    return "\n\n".join(parts).strip()
